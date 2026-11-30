# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Token-authenticated GitHub API access to this commit's CI artifact."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any

from sphinx.errors import ExtensionError

API_URL = "https://api.github.com"
_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}


def resolve_token(environ: Mapping[str, str]) -> str:
    """Return GITHUB_TOKEN or GH_TOKEN, or raise with guidance."""
    # A stray newline would make http.client echo the token in its error.
    token = (environ.get("GITHUB_TOKEN") or environ.get("GH_TOKEN") or "").strip()
    if not token:
        raise ExtensionError(
            "doc-exec: artifact mode needs a GitHub token that can read Actions. "
            "Run `export GITHUB_TOKEN=$(gh auth token)`, or use DOC_EXEC_MODE=release."
        )
    return token


class _StripAuthRedirect(urllib.request.HTTPRedirectHandler):
    """Drop the token when GitHub redirects the download to signed storage."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None:
            for key in [k for k in new.headers if k.lower() == "authorization"]:
                del new.headers[key]
        return new


def _get(url: str, token: str) -> bytes:
    request = urllib.request.Request(  # noqa: S310
        url, headers={**_HEADERS, "Authorization": f"Bearer {token}"}
    )
    opener = urllib.request.build_opener(_StripAuthRedirect())
    try:
        with opener.open(request, timeout=120) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        headers = exc.headers or {}
        retry_after = headers.get("Retry-After")
        if exc.code in (403, 429) and (headers.get("X-RateLimit-Remaining") == "0" or retry_after):
            wait = f"Wait {retry_after} seconds" if retry_after else "Wait"
            raise ExtensionError(
                f"doc-exec: GitHub API rate limit reached (HTTP {exc.code}). {wait} and re-run."
            ) from exc
        if exc.code in (401, 403):
            raise ExtensionError(
                f"doc-exec: GitHub rejected the token (HTTP {exc.code}). Check that "
                "GITHUB_TOKEN or GH_TOKEN is valid and can read Actions."
            ) from exc
        raise


def _get_json(path: str, token: str) -> Any:
    return json.loads(_get(f"{API_URL}{path}", token))


def fetch_artifact_zip(
    repo: str, commit: str, workflow: str, name: str, token: str
) -> bytes | None:
    """Return the named artifact of workflow's latest successful run for commit.

    Returns None when the workflow has no successful run for commit.
    """
    try:
        _get_json(f"/repos/{repo}/commits/{commit}", token)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 422):
            raise ExtensionError(
                f"doc-exec: commit {commit} is not on GitHub yet. Push it, wait for "
                f"{workflow} to finish, then re-run."
            ) from exc
        raise
    query = urllib.parse.urlencode({"head_sha": commit, "status": "success", "per_page": 1})
    workflow_path = urllib.parse.quote(workflow, safe="")
    try:
        runs = _get_json(f"/repos/{repo}/actions/workflows/{workflow_path}/runs?{query}", token)[
            "workflow_runs"
        ]
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise ExtensionError(
                f"doc-exec: workflow {workflow} was not found in {repo}. Set "
                "doc_exec_execute_workflow in conf.py to your execute workflow's file name."
            ) from exc
        raise
    if not runs:
        return None
    run_id = runs[0]["id"]
    listing = _get_json(f"/repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100", token)
    url = next(
        (a["archive_download_url"] for a in listing["artifacts"] if a.get("name") == name), None
    )
    if url is None:
        raise ExtensionError(
            f"doc-exec: run {run_id} of {workflow} has no {name!r} artifact. "
            "Check that the run uploaded it, then re-run."
        )
    if not url.startswith(f"{API_URL}/"):
        raise ExtensionError(f"doc-exec: unexpected download URL {url!r} for {name!r}")
    try:
        return _get(url, token)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410):
            raise ExtensionError(
                f"doc-exec: the {name!r} artifact for {commit} has expired or was deleted. "
                f"Push a new commit, wait for {workflow}, then re-run."
            ) from exc
        raise
