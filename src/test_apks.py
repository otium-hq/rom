from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest

from src.apks import cached
from src.config import ApkConfig


def test_a_bad_download_is_not_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mirror's bad day must not fail every later run as well."""
    # arrange
    answers = [BytesIO(b"502 Bad Gateway"), BytesIO(b"the apk")]
    monkeypatch.setattr("urllib.request.urlopen", lambda _url: answers.pop(0))
    apk = ApkConfig(
        url="https://example.org/a.apk", sha256=sha256(b"the apk").hexdigest()
    )
    with pytest.raises(ValueError, match="pinned sha256"):
        cached(apk, tmp_path)
    # act
    path = cached(apk, tmp_path)
    # assert
    assert path.read_bytes() == b"the apk"
