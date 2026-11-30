# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

import urllib.error

import pytest

from doc_exec import release


@pytest.mark.parametrize(
    ("branch", "tag"), [("main", "doc-exec-main"), ("track/1", "doc-exec-track-1")]
)
def test_release_tag(branch, tag):
    assert release.release_tag(branch) == tag


@pytest.mark.parametrize(
    ("environ", "expected"),
    [
        ({}, "main"),
        ({"READTHEDOCS_VERSION_TYPE": "external", "READTHEDOCS_GIT_IDENTIFIER": "42"}, "main"),
        ({"READTHEDOCS_VERSION_TYPE": "tag", "READTHEDOCS_GIT_IDENTIFIER": "v1"}, "main"),
        ({"READTHEDOCS_VERSION_TYPE": "branch", "READTHEDOCS_GIT_IDENTIFIER": "main"}, "main"),
    ],
)
def test_resolve_branch(environ, expected):
    assert release.resolve_branch(environ, "main") == expected


def test_resolve_branch_reports_stale_setting(monkeypatch):
    messages = []
    monkeypatch.setattr(release.logger, "info", messages.append)
    environ = {"READTHEDOCS_VERSION_TYPE": "branch", "READTHEDOCS_GIT_IDENTIFIER": "2/main"}
    assert release.resolve_branch(environ, "track/1") == "2/main"
    assert "doc_exec_branch" in messages[0]


def test_asset_url():
    assert release.asset_url("o/r", "track/1", release.ZIP_ASSET) == (
        "https://github.com/o/r/releases/download/doc-exec-track-1/executed-notebooks.zip"
    )


def test_download(http_server, monkeypatch):
    monkeypatch.setattr(release, "GITHUB_URL", http_server.base)
    http_server.routes["/ok"] = (200, {}, b"data")
    http_server.routes["/broken"] = (500, {}, b"")
    assert release.download(f"{http_server.base}/ok") == b"data"
    assert release.download(f"{http_server.base}/missing") is None
    with pytest.raises(urllib.error.HTTPError):
        release.download(f"{http_server.base}/broken")


def test_wait_for_commit_returns_once_fresh(monkeypatch):
    replies = iter([None, b"old\n", b"abc\n"])
    monkeypatch.setattr(release, "download", lambda url: next(replies))
    sleeps = []
    fresh = release.wait_for_commit(
        "o/r", "main", "abc", 180, sleep=sleeps.append, clock=lambda: 0.0
    )
    assert fresh
    assert sleeps == [release.POLL_INTERVAL, release.POLL_INTERVAL]


def test_wait_for_commit_gives_up_at_timeout(monkeypatch):
    monkeypatch.setattr(release, "download", lambda url: b"old\n")
    now = iter([0.0, 0.0, 100.0, 200.0])
    fresh = release.wait_for_commit(
        "o/r", "main", "abc", 180, sleep=lambda s: None, clock=lambda: next(now)
    )
    assert not fresh


def test_wait_for_commit_treats_network_errors_as_not_ready(monkeypatch):
    replies = iter([urllib.error.URLError("down"), b"abc"])

    def fake(url):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(release, "download", fake)
    assert release.wait_for_commit(
        "o/r", "main", "abc", 180, sleep=lambda s: None, clock=lambda: 0.0
    )
