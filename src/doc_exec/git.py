# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Read the GitHub repository and HEAD commit from the local checkout."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from sphinx.errors import ExtensionError

_REMOTE = re.compile(
    r"^(?:https?://(?:[^@/]+@)?|ssh://git@|git@)github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$"
)
_REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def check_repo(repo: str) -> str:
    """Return repo if it is a plain owner/name, otherwise raise."""
    if not _REPO.fullmatch(repo) or any(part in (".", "..") for part in repo.split("/")):
        raise ExtensionError(f"doc-exec: {repo!r} is not an owner/name GitHub repository")
    return repo


def parse_repo(url: str) -> str:
    """Return owner/name from a GitHub remote URL."""
    match = _REMOTE.search(url.strip())
    if not match:
        raise ExtensionError(
            f"doc-exec: cannot read owner/name from remote URL {url!r}; "
            "set doc_exec_repo in conf.py"
        )
    return check_repo(f"{match[1]}/{match[2]}")


def _git(cwd: Path, *args: str) -> str:
    try:
        result = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ExtensionError(f"doc-exec: git {' '.join(args)} failed in {cwd}: {exc}") from exc
    return result.stdout.strip()


def repo_from_remote(srcdir: Path) -> str:
    """Return owner/name from the origin remote of the checkout containing srcdir."""
    return parse_repo(_git(srcdir, "config", "--get", "remote.origin.url"))


def head_commit(srcdir: Path) -> str:
    """Return the HEAD commit SHA of the checkout containing srcdir."""
    return _git(srcdir, "rev-parse", "HEAD")
