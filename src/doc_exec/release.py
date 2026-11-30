# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Public per-branch release: tag rule, branch choice, download and freshness polling."""

from __future__ import annotations

import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping

from sphinx.util import logging

logger = logging.getLogger(__name__)

GITHUB_URL = "https://github.com"
ZIP_ASSET = "executed-notebooks.zip"
COMMIT_ASSET = "commit.txt"
POLL_INTERVAL = 15


def release_tag(branch: str) -> str:
    """Return the release tag that holds the outputs published from branch."""
    return "doc-exec-" + branch.replace("/", "-")


def resolve_branch(environ: Mapping[str, str], configured: str) -> str:
    """Return the RTD branch on RTD branch builds, otherwise doc_exec_branch."""
    branch = environ.get("READTHEDOCS_GIT_IDENTIFIER", "")
    if environ.get("READTHEDOCS_VERSION_TYPE") != "branch" or not branch:
        return configured
    if branch != configured:
        logger.info(
            f"doc-exec: building branch {branch} but doc_exec_branch is {configured!r}; "
            "update doc_exec_branch in conf.py on this branch"
        )
    return branch


def asset_url(repo: str, branch: str, asset: str) -> str:
    """Return the public download URL of a release asset."""
    tag = urllib.parse.quote(release_tag(branch), safe="")
    return f"{GITHUB_URL}/{repo}/releases/download/{tag}/{asset}"


def download(url: str) -> bytes | None:
    """Return the body at url, or None on HTTP 404. Other errors raise."""
    try:
        with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310
            return response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def wait_for_commit(
    repo: str,
    branch: str,
    commit: str,
    timeout: float,
    *,
    sleep: Callable[[float], object] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Poll the branch's commit.txt until it equals commit; return False on timeout."""
    deadline = clock() + timeout
    url = asset_url(repo, branch, COMMIT_ASSET)
    while True:
        try:
            published = download(url)
        except OSError:
            published = None
        if published is not None and published.decode(errors="replace").strip() == commit:
            return True
        if clock() >= deadline:
            return False
        sleep(POLL_INTERVAL)
