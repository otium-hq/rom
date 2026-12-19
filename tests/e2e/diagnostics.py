"""On a failed push case, attach the phone's recent logcat to the report.

Reason: a delivery that misses the bar fails on the host side only; what the apps saw (TLS, connect
errors, freezes) is only in the phone's log, and CI runs leave nothing else behind.
"""

from collections.abc import Generator
from typing import Final

import pytest
from testcontainers.core.container import DockerContainer

LOGCAT_LINES: Final = 300


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
) -> Generator[None, pytest.TestReport, pytest.TestReport]:
    """Adds a `phone logcat` section to failed reports of tests that have the phone."""
    report = yield
    phone = getattr(item, "funcargs", {}).get("phone")
    if report.failed and isinstance(phone, DockerContainer):
        result = phone.exec(["adb", "logcat", "-d", "-t", str(LOGCAT_LINES)])
        report.sections.append(("phone logcat", result.output.decode(errors="replace")))
    return report
