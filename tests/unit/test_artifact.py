# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

import json

import pytest
from sphinx.errors import ExtensionError

from doc_exec import artifact

REPO = "o/r"
SHA = "abc"
RUNS = (
    f"/repos/{REPO}/actions/workflows/execute.yaml/runs?head_sha={SHA}&status=success&per_page=1"
)
ARTIFACTS = f"/repos/{REPO}/actions/runs/7/artifacts?per_page=100"
ZIP = f"/repos/{REPO}/actions/artifacts/9/zip"


def _blob(handler):
    if handler.headers.get("Authorization"):
        return (401, {}, b"")
    return (200, {}, b"ZIPDATA")


@pytest.fixture
def api(http_server, monkeypatch):
    monkeypatch.setattr(artifact, "API_URL", http_server.base)
    routes = http_server.routes
    routes[f"/repos/{REPO}/commits/{SHA}"] = (200, {}, b"{}")
    routes[RUNS] = (200, {}, json.dumps({"workflow_runs": [{"id": 7}]}).encode())
    listing = {
        "artifacts": [
            {"name": "executed-notebooks", "archive_download_url": f"{http_server.base}{ZIP}"}
        ]
    }
    routes[ARTIFACTS] = (200, {}, json.dumps(listing).encode())
    routes[ZIP] = (302, {"Location": f"{http_server.base}/storage/blob"}, b"")
    routes["/storage/blob"] = _blob
    return http_server


def fetch():
    return artifact.fetch_artifact_zip(REPO, SHA, "execute.yaml", "executed-notebooks", "tkn")


def test_resolve_token():
    assert artifact.resolve_token({"GH_TOKEN": "b"}) == "b"
    assert artifact.resolve_token({"GH_TOKEN": "b\r\n"}) == "b"
    assert artifact.resolve_token({"GITHUB_TOKEN": "a", "GH_TOKEN": "b"}) == "a"
    with pytest.raises(ExtensionError, match="GITHUB_TOKEN"):
        artifact.resolve_token({})


def test_downloads_zip_and_strips_auth_on_redirect(api):
    assert fetch() == b"ZIPDATA"
    assert api.requests[0][1]["Authorization"] == "Bearer tkn"


def test_no_successful_run_returns_none(api):
    api.routes[RUNS] = (200, {}, b'{"workflow_runs": []}')
    assert fetch() is None


@pytest.mark.parametrize("status", [404, 422])
def test_unpushed_commit(api, status):
    api.routes[f"/repos/{REPO}/commits/{SHA}"] = (status, {}, b"")
    with pytest.raises(ExtensionError, match="not on GitHub"):
        fetch()


def test_unknown_workflow(api):
    del api.routes[RUNS]
    with pytest.raises(ExtensionError, match="doc_exec_execute_workflow"):
        fetch()


def test_rejected_token(api):
    api.routes[f"/repos/{REPO}/commits/{SHA}"] = (401, {}, b"")
    with pytest.raises(ExtensionError, match="rejected the token"):
        fetch()


def test_rate_limit(api):
    api.routes[f"/repos/{REPO}/commits/{SHA}"] = (403, {"X-RateLimit-Remaining": "0"}, b"")
    with pytest.raises(ExtensionError, match="rate limit"):
        fetch()


def test_expired_artifact(api):
    api.routes[ZIP] = (410, {}, b"")
    with pytest.raises(ExtensionError, match="expired"):
        fetch()


def test_missing_artifact(api):
    api.routes[ARTIFACTS] = (200, {}, b'{"artifacts": []}')
    with pytest.raises(ExtensionError, match="has no 'executed-notebooks' artifact"):
        fetch()


def test_rejects_download_url_on_another_host(api):
    listing = {
        "artifacts": [
            {"name": "executed-notebooks", "archive_download_url": "https://elsewhere.example/zip"}
        ]
    }
    api.routes[ARTIFACTS] = (200, {}, json.dumps(listing).encode())
    with pytest.raises(ExtensionError, match="unexpected download URL"):
        fetch()
