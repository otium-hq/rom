import io
import json
import logging
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

from src.config import load_config
import pytest
from pydantic import ValidationError

import src.release as release
from src.release import GitlabEnv, publish, release_files


class TestReleaseFiles:
    """release_files names what a release publishes."""

    def test_publishes_the_image_and_the_kernel(self, tmp_path: Path) -> None:
        """The ROM image and the kernel tarball are the release's files."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        # act
        files = release_files(config, "lineage-24.0-7")
        # assert
        assert [(f.package, f.path.name) for f in files] == [
            ("rom", "sdk_phone_x86_64-lineage-24.0-7.zip"),
            ("kernel", "kernel-6.12-lineage-24.0-7.tar.gz"),
        ]


class TestGitlabEnv:
    """GitlabEnv only sends the job token over https."""

    def test_rejects_a_non_https_api(self) -> None:
        """A file:// or http:// API URL fails before any request."""
        # arrange
        fields = {
            "project_id": "1",
            "commit_sha": "a",
            "pipeline_iid": "1",
            "job_token": "dummy",  # nosec B105 -- fake token
        }
        # act / assert
        with pytest.raises(ValidationError):
            GitlabEnv(api_url="file:///etc/passwd", **fields)


class _Response:
    """A urlopen response stand-in: a status and an empty body."""

    def __init__(self, status: int = 201) -> None:
        self.status = status

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self) -> bytes:
        return b"{}"


def _gitlab() -> GitlabEnv:
    """A GitlabEnv for tests: dummy token, no network."""
    return GitlabEnv(
        api_url="https://gitlab.com/api/v4",
        project_id="7",
        commit_sha="abc",
        pipeline_iid="42",
        job_token="dummy",  # noqa: S106  # nosec B105,B106 -- fake token
    )


class TestRequest:
    """_request labels its body and repeats GitLab's error text."""

    def test_labels_a_json_body(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """GitLab reads an unlabelled body as form data; JSON must say so."""
        # arrange
        seen: list[urllib.request.Request] = []

        def fake_urlopen(request: urllib.request.Request) -> _Response:
            seen.append(request)
            return _Response()

        monkeypatch.setattr(release.urllib.request, "urlopen", fake_urlopen)
        # act
        release._request(
            _gitlab(),
            "POST",
            "https://gitlab.com/api/v4/projects/7/releases",
            b"{}",
            content_type="application/json",
        )
        # assert
        assert seen[0].get_header("Content-type") == "application/json"

    def test_reports_the_error_body(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """A 400 logs GitLab's own message, not just "HTTP Error 400", then raises."""
        # arrange
        body = b'{"error":"tag_name is missing"}'

        def fake_urlopen(request: urllib.request.Request) -> _Response:
            raise urllib.error.HTTPError(
                request.full_url, 400, "Bad Request", Message(), io.BytesIO(body)
            )

        monkeypatch.setattr(release.urllib.request, "urlopen", fake_urlopen)
        # act / assert
        with caplog.at_level(logging.ERROR), pytest.raises(urllib.error.HTTPError):
            release._request(
                _gitlab(),
                "POST",
                "https://gitlab.com/api/v4/projects/7/releases",
                b"{}",
            )
        assert "tag_name is missing" in caplog.text


class TestPublish:
    """publish uploads both packages, then cuts the release as JSON."""

    def test_uploads_then_cuts_the_release(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Two package uploads, then one release POST that links both."""
        # arrange
        config = load_config()
        config.rom.dir = tmp_path
        image = tmp_path / "zips" / config.rom.target / f"{config.rom.target}.zip"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"rom")
        out = tmp_path / "kernel" / "out"
        out.mkdir(parents=True)
        (out / "vmlinux").write_bytes(b"kernel")
        seen: list[tuple[str, str, str | None, Any]] = []

        def fake_urlopen(request: urllib.request.Request) -> _Response:
            seen.append(
                (
                    request.get_method(),
                    request.full_url.rsplit("/", 1)[-1],
                    request.get_header("Content-type"),
                    request.data,
                )
            )
            return _Response()

        monkeypatch.setattr(release.urllib.request, "urlopen", fake_urlopen)
        # act
        version = publish(config, _gitlab())
        # assert
        assert version == f"{config.rom.branch}-42"
        assert [s[0] for s in seen] == ["PUT", "PUT", "POST"]
        assert seen[0][2] == "application/octet-stream"
        assert seen[2][1] == "releases"
        assert seen[2][2] == "application/json"
        body = json.loads(seen[2][3])
        assert body["tag_name"] == version
        assert [link["name"] for link in body["assets"]["links"]] == [
            seen[0][1],
            seen[1][1],
        ]
