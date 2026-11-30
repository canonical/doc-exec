# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

import subprocess

import pytest
from sphinx.errors import ExtensionError

from doc_exec import git


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/canonical/wordpress-k8s-operator.git",
        "https://github.com/canonical/wordpress-k8s-operator",
        "git@github.com:canonical/wordpress-k8s-operator.git",
        "ssh://git@github.com/canonical/wordpress-k8s-operator/",
    ],
)
def test_parse_repo(url):
    assert git.parse_repo(url) == "canonical/wordpress-k8s-operator"


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.com/a/b.git",
        "https://notgithub.com/a/b.git",
        "https://evil.example/github.com/a/b.git",
    ],
)
def test_parse_repo_rejects_other_hosts(url):
    with pytest.raises(ExtensionError, match="doc_exec_repo"):
        git.parse_repo(url)


@pytest.mark.parametrize("repo", ["../x", "a/..", "a/b/c", "a", "a/b?c"])
def test_check_repo_rejects_unsafe_values(repo):
    with pytest.raises(ExtensionError):
        git.check_repo(repo)


def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_repo_and_commit_from_checkout(tmp_path):
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "remote", "add", "origin", "git@github.com:o/r.git")
    _git(
        tmp_path,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@example.com",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "--allow-empty",
        "-m",
        "x",
    )
    docs = tmp_path / "docs"
    docs.mkdir()
    assert git.repo_from_remote(docs) == "o/r"
    assert len(git.head_commit(docs)) == 40


def test_git_failure_is_an_extension_error(tmp_path):
    with pytest.raises(ExtensionError, match="git config"):
        git.repo_from_remote(tmp_path)
