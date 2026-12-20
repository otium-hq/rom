import json
import logging
import os
import shutil
import tarfile
import urllib.error
import urllib.request
from typing import IO
from pathlib import Path

from pydantic import BaseModel, field_validator

from src.config import Config
from src.kernel import kernel_out
from src.rom import image_path


class ReleaseFile(BaseModel):
    """One file of a release and the generic package it goes in."""

    package: str
    path: Path


class GitlabEnv(BaseModel):
    """What a CI job knows about its project; the token is a secret from the environment."""

    api_url: str
    project_id: str
    commit_sha: str
    pipeline_iid: str
    job_token: str

    @field_validator("api_url")
    @classmethod
    def _https_only(cls, url: str) -> str:
        # Reason: urlopen also follows file:// and custom schemes; the token must only go to https
        if not url.startswith("https://"):
            raise ValueError(f"CI_API_V4_URL must be https, got {url}")
        return url

    @classmethod
    def from_environ(cls) -> GitlabEnv:
        """Read GitLab's predefined CI variables."""
        return cls(
            api_url=os.environ["CI_API_V4_URL"],
            project_id=os.environ["CI_PROJECT_ID"],
            commit_sha=os.environ["CI_COMMIT_SHA"],
            pipeline_iid=os.environ["CI_PIPELINE_IID"],
            job_token=os.environ["CI_JOB_TOKEN"],
        )


def release_files(config: Config, version: str) -> list[ReleaseFile]:
    """The files a release publishes, named for its version."""
    out = config.rom.dir / "release"
    kernel_name = f"kernel-{config.kernel.kernel_use}-{version}.tar.gz"
    return [
        ReleaseFile(package="rom", path=out / f"{config.rom.target}-{version}.zip"),
        ReleaseFile(package="kernel", path=out / kernel_name),
    ]


def _stage(config: Config, files: list[ReleaseFile]) -> None:
    """Copy the image and pack the kernel under their release names."""
    rom, kernel = files
    shutil.rmtree(rom.path.parent, ignore_errors=True)
    rom.path.parent.mkdir(parents=True)
    shutil.copyfile(image_path(config), rom.path)
    with tarfile.open(kernel.path, "w:gz") as tar:
        tar.add(kernel_out(config), arcname=".")


def _request(
    gitlab: GitlabEnv,
    method: str,
    url: str,
    body: IO[bytes] | bytes,
    content_type: str = "application/octet-stream",
) -> None:
    """Send one authenticated request to the GitLab API; raises on any non-2xx."""
    # Reason: urllib, not curl, so the job token never shows in the shared host's process list
    request = urllib.request.Request(  # noqa: S310 -- api_url is validated https
        url,
        data=body,
        method=method,
        # Reason: GitLab parses an unlabelled body as form data, so a JSON call without
        # Content-Type fails with 400 "tag_name is missing" no matter which token signs it
        headers={"JOB-TOKEN": gitlab.job_token, "Content-Type": content_type},
    )
    try:
        with urllib.request.urlopen(request) as response:  # noqa: S310  # nosec B310
            logging.info("%s %s -> %s", method, url, response.status)
    except urllib.error.HTTPError as error:
        # Reason: urlopen says only "HTTP Error 400"; GitLab puts the real reason in the body
        logging.exception(
            "%s %s -> %s %s",
            method,
            url,
            error.code,
            error.read().decode(errors="replace"),
        )
        raise


def publish(config: Config, gitlab: GitlabEnv) -> str:
    """Upload the image and kernel as generic packages and cut a GitLab release; returns its tag."""
    version = f"{config.rom.branch}-{gitlab.pipeline_iid}"
    files = release_files(config, version)
    _stage(config, files)
    project = f"{gitlab.api_url}/projects/{gitlab.project_id}"
    links = []
    for file in files:
        url = f"{project}/packages/generic/{file.package}/{version}/{file.path.name}"
        with open(file.path, "rb") as body:
            _request(gitlab, "PUT", url, body)
        links.append({"name": file.path.name, "url": url, "link_type": "package"})
    release = {
        "tag_name": version,
        "ref": gitlab.commit_sha,
        "assets": {"links": links},
    }
    _request(
        gitlab,
        "POST",
        f"{project}/releases",
        json.dumps(release).encode(),
        content_type="application/json",
    )
    return version
