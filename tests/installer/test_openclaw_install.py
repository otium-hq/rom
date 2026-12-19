"""otium-openclaw-install: root verifies a staged, signed openclaw bundle before installing it."""

from collections.abc import Iterator
from typing import Final

import pytest
from testcontainers.core.container import DockerContainer

from src.config import ROOT

# Reason: the ROM ships Node 24, so the installer is tested on the same major
NODE_IMAGE: Final = "node:24-bookworm-slim"
INSTALLER: Final = "/otium/bin/otium-openclaw-install"


@pytest.fixture(scope="session")
def node() -> Iterator[DockerContainer]:
    """A Node 24 container with the installer and the bundle helper mounted read-only."""
    with (
        DockerContainer(NODE_IMAGE)
        .with_volume_mapping(str(ROOT / "vendor" / "otium" / "bin"), "/otium/bin")
        .with_volume_mapping(str(ROOT / "tests" / "installer"), "/t")
        .with_command("sleep infinity") as container
    ):
        yield container


def sh(node: DockerContainer, script: str) -> tuple[int, str]:
    """Run a shell script in the container; return (exit code, combined output)."""
    result = node.exec(["bash", "-c", script])
    # exit_code is None only for detached execs, which this never runs
    assert result.exit_code is not None
    return result.exit_code, result.output.decode()


def stage(node: DockerContainer, case: str, version: str, tamper: str = "") -> str:
    """Stage a signed bundle for `case` and return the case's work dir."""
    work = f"/work/{case}"
    code, out = sh(
        node, f"node /t/make_bundle.mjs {work}/keys {work}/staging {version} {tamper}"
    )
    assert code == 0, out
    return work


def install(node: DockerContainer, work: str, *flags: str) -> tuple[int, str]:
    """Run the installer against a case's staging dir, install root and public key."""
    args = (
        f"--staging {work}/staging --root {work}/root --pubkey {work}/keys/bundle.pub"
    )
    return sh(node, f"node {INSTALLER} {args} {' '.join(flags)}")


class TestOpenclawInstall:
    """The installer runs as root and is phone sudo's only way to change openclaw."""

    def test_a_signed_bundle_becomes_current(self, node: DockerContainer) -> None:
        """A bundle signed by the ROM's key installs and becomes current."""
        # arrange
        work = stage(node, "happy", "2026.12.4")
        expected = "openclaw 2026.12.4"
        # act
        code, out = install(node, work)
        # assert
        assert code == 0, out
        _, actual = sh(node, f"node {work}/root/current/openclaw/openclaw.mjs")
        assert actual.strip() == expected

    @pytest.mark.parametrize(
        ("case", "tamper", "expected"),
        [
            ("tampered", "bundle", "sha-mismatch"),
            ("forged", "signature", "bad-signature"),
        ],
    )
    def test_a_bad_bundle_is_refused_and_nothing_installs(
        self, node: DockerContainer, case: str, tamper: str, expected: str
    ) -> None:
        """A tampered bundle or forged signature is refused before anything unpacks."""
        # arrange
        work = stage(node, case, "2026.12.4", tamper)
        # act
        code, _ = install(node, work)
        # assert
        _, result = sh(node, f"cat {work}/staging/result.json")
        _, listing = sh(node, f"ls -A {work}/root 2>/dev/null")
        assert (code != 0, result, listing.strip()) == (
            True,
            f'{{"ok":false,"error":"{expected}"}}',
            "",
        )

    def test_a_downgrade_is_refused_and_current_stays(
        self, node: DockerContainer
    ) -> None:
        """Staging can't roll openclaw back to an older signed version."""
        # arrange
        work = stage(node, "downgrade", "2026.12.4")
        install(node, work)
        stage(node, "downgrade", "2026.12.1")
        # act
        code, _ = install(node, work)
        # assert
        _, current = sh(node, f"readlink {work}/root/current")
        _, result = sh(node, f"cat {work}/staging/result.json")
        assert (code != 0, current.strip(), result) == (
            True,
            "2026.12.4",
            '{"ok":false,"error":"downgrade"}',
        )

    def test_root_may_force_a_downgrade(self, node: DockerContainer) -> None:
        """Root alone may roll back, with an explicit flag."""
        # arrange
        work = stage(node, "forced", "2026.12.4")
        install(node, work)
        stage(node, "forced", "2026.12.1")
        # act
        code, out = install(node, work, "--allow-downgrade")
        # assert
        assert code == 0, out
        _, current = sh(node, f"readlink {work}/root/current")
        assert current.strip() == "2026.12.1"

    def test_installs_are_root_only(self, node: DockerContainer) -> None:
        """The install root and each version dir are 0700."""
        # arrange
        work = stage(node, "modes", "2026.12.4")
        expected = "700 700"
        # act
        install(node, work)
        # assert
        _, actual = sh(node, f"stat -c %a {work}/root {work}/root/2026.12.4 | xargs")
        assert actual.strip() == expected

    def test_no_ready_marker_is_a_no_op(self, node: DockerContainer) -> None:
        """A half-written staging dir (no `ready`) is left alone."""
        # arrange
        work = stage(node, "unready", "2026.12.4")
        sh(node, f"rm {work}/staging/ready")
        # act
        code, out = install(node, work)
        # assert
        _, listing = sh(node, f"ls -A {work}/root 2>/dev/null")
        assert (code, listing.strip()) == (0, ""), out

    def test_a_new_version_restarts_the_node_host_once(
        self, node: DockerContainer
    ) -> None:
        """A flip asks init to restart the node host; reinstalling the same version doesn't."""
        # arrange
        work = stage(node, "restart", "2026.12.4")
        fake = (
            f"mkdir -p {work}/bin && printf '#!/bin/sh\\necho \"$@\" >> {work}/setprop.log\\n'"
            f" > {work}/bin/setprop && chmod 755 {work}/bin/setprop"
        )
        sh(node, fake)
        restart = f"PATH={work}/bin:$PATH node {INSTALLER} --restart otium_node_sudo"
        args = f"--staging {work}/staging --root {work}/root --pubkey {work}/keys/bundle.pub"
        # act
        sh(node, f"{restart} {args}")
        stage(node, "restart", "2026.12.4")
        sh(node, f"{restart} {args}")
        # assert
        _, actual = sh(node, f"cat {work}/setprop.log")
        assert actual == "ctl.restart otium_node_sudo\n"

    def test_every_keeps_checking_for_new_bundles(self, node: DockerContainer) -> None:
        """--every polls staging, so a bundle staged later still installs without a reboot."""
        # arrange
        work = "/work/poll"
        args = f"--staging {work}/staging --root {work}/root --pubkey {work}/keys/bundle.pub"
        sh(
            node,
            f"mkdir -p {work}/staging && node /t/make_bundle.mjs {work}/keys /tmp/x 0.0.0",
        )
        sh(
            node,
            f"(timeout 6 node {INSTALLER} --every 1 {args} > {work}/poll.log 2>&1 &)",
        )
        # act
        stage(node, "poll", "2026.12.4")
        sh(node, "sleep 3")
        # assert
        _, actual = sh(node, f"readlink {work}/root/current")
        assert actual.strip() == "2026.12.4"
