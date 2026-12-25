# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Sphinx entry point: loads myst-nb, applies the mode and seeds jupyter-cache."""

from __future__ import annotations

import os
from importlib.metadata import version
from pathlib import Path
from typing import Any

import myst_nb.sphinx_ext
from sphinx.application import Sphinx
from sphinx.config import Config
from sphinx.errors import ExtensionError
from sphinx.util import logging

from doc_exec import artifact, cache, git, mode, preflight, prompts, release

logger = logging.getLogger(__name__)

ARTIFACT_NAME = "executed-notebooks"
STATIC = Path(__file__).parent / "static"


def setup(app: Sphinx) -> dict[str, Any]:
    """Register doc-exec with Sphinx."""
    _load_myst_nb(app)
    app.add_config_value("doc_exec_repo", "", "", str)
    app.add_config_value("doc_exec_branch", "main", "", str)
    app.add_config_value("doc_exec_wait_timeout", 180, "", int)
    app.add_config_value("doc_exec_execute_workflow", "execute-notebooks.yaml", "", str)
    app.add_config_value("doc_exec_output_style", True, "html", bool)
    app.connect("config-inited", _on_config_inited)
    # Before myst-nb's builder-inited (priority 500) reads the execution config.
    app.connect("builder-inited", _on_builder_inited, priority=400)
    app.connect("html-page-context", _on_html_page_context)
    return {
        "version": version("doc-exec"),
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }


def _load_myst_nb(app: Sphinx) -> None:
    """Load myst-nb even when canonical-sphinx has already loaded myst-parser."""
    if "canonical_sphinx" in app.config.extensions:
        app.setup_extension("canonical_sphinx")
    if "myst_parser" not in app.extensions:
        app.setup_extension("myst_nb")
        return
    original = myst_nb.sphinx_ext.setup_myst_parser
    myst_nb.sphinx_ext.setup_myst_parser = lambda app: None
    try:
        app.setup_extension("myst_nb")
    finally:
        myst_nb.sphinx_ext.setup_myst_parser = original


def _on_config_inited(app: Sphinx, config: Config) -> None:
    current = mode.resolve_mode(os.environ)
    mode.apply_config(config, current)
    if current == "execute":
        # Sphinx reads app.parallel when the read phase starts, so this runs notebooks serially.
        app.parallel = 1
    if config.doc_exec_output_style:
        # A new list: Sphinx shares the default one between in-process builds.
        config.html_static_path = [*config.html_static_path, str(STATIC)]
        # After myst-nb's and the theme's stylesheets, which it overrides.
        app.add_css_file("doc-exec.css", priority=900)


def _on_html_page_context(
    app: Sphinx, pagename: str, templatename: str, context: dict[str, Any], doctree: Any
) -> None:
    body = context.get("body", "")
    if app.config.doc_exec_output_style and "cell_input" in body:
        context["body"] = prompts.add_prompts(body)


def _on_builder_inited(app: Sphinx) -> None:
    current = mode.resolve_mode(os.environ)
    srcdir = Path(app.srcdir)
    cache_path = cache.cache_dir(app.config.nb_execution_cache_path, app.outdir)
    cache.ensure_ignored_dir(Path(app.outdir).parent / "jupyter_execute")
    cache.ensure_ignored_dir(cache_path)
    if current == "off":
        return
    notebooks = cache.find_notebooks(srcdir, app.config.exclude_patterns)
    cache.init_db(cache_path)
    if current == "execute":
        preflight.ensure_kernels(preflight.check_sources(srcdir, notebooks))
    elif current == "rtd":
        _seed_on_rtd(app, srcdir, cache_path, notebooks)
    else:
        _seed_for_preview(app, current, srcdir, cache_path, notebooks)


def _repo(app: Sphinx, srcdir: Path) -> str:
    configured = app.config.doc_exec_repo
    return git.check_repo(configured) if configured else git.repo_from_remote(srcdir)


def _seed_on_rtd(app: Sphinx, srcdir: Path, cache_path: Path, notebooks: list[str]) -> None:
    try:
        repo = _repo(app, srcdir)
        branch = release.resolve_branch(os.environ, app.config.doc_exec_branch)
        commit = os.environ.get("READTHEDOCS_GIT_COMMIT_HASH", "")
        if os.environ.get("READTHEDOCS_VERSION_TYPE") == "branch" and commit:
            logger.info(f"doc-exec: waiting for {release.release_tag(branch)} to reach {commit}")
            timeout = app.config.doc_exec_wait_timeout
            if not release.wait_for_commit(repo, branch, commit, timeout):
                logger.info("doc-exec: the release is older than this commit")
        url = release.asset_url(repo, branch, release.ZIP_ASSET)
        data = release.download(url)
        if data is None:
            misses = dict.fromkeys(notebooks, f"{url} does not exist")
        else:
            misses = cache.seed(cache_path, srcdir, notebooks, cache.read_zip(data))
    except Exception as exc:  # an RTD build must never fail because of doc-exec
        misses = dict.fromkeys(notebooks, f"published outputs could not be used: {exc}")
    for rel, reason in misses.items():
        logger.info(f"doc-exec: {rel} renders without outputs because {reason}")
    if misses:
        app.config.nb_execution_excludepatterns = [
            *app.config.nb_execution_excludepatterns,
            *cache.exclusion_patterns(srcdir, misses),
        ]


def _seed_for_preview(
    app: Sphinx, current: str, srcdir: Path, cache_path: Path, notebooks: list[str]
) -> None:
    if cache.all_hit(cache_path, srcdir, notebooks):
        return
    source, data = _preview_zip(app, current, srcdir)
    misses = cache.seed(cache_path, srcdir, notebooks, cache.read_zip(data))
    if misses:
        details = "\n".join(f"  {rel}: {reason}" for rel, reason in misses.items())
        raise ExtensionError(
            f"doc-exec: outputs from {source} do not match the source notebooks:\n{details}\n"
            "Commit and push the notebooks, wait for the execute workflow, then re-run."
        )


def _preview_zip(app: Sphinx, current: str, srcdir: Path) -> tuple[str, bytes]:
    repo = _repo(app, srcdir)
    branch = app.config.doc_exec_branch
    url = release.asset_url(repo, branch, release.ZIP_ASSET)
    try:
        if current == "artifact":
            token = artifact.resolve_token(os.environ)
            commit = git.head_commit(srcdir)
            workflow = app.config.doc_exec_execute_workflow
            data = artifact.fetch_artifact_zip(repo, commit, workflow, ARTIFACT_NAME, token)
            if data is not None:
                return f"the {ARTIFACT_NAME} artifact of {workflow} for {commit}", data
            logger.info(f"doc-exec: no successful {workflow} run for {commit}; using {url}")
        data = release.download(url)
    except OSError as exc:
        raise ExtensionError(
            f"doc-exec: could not download published outputs: {exc}. "
            "Check your connection, then re-run."
        ) from exc
    if data is None:
        raise ExtensionError(
            f"doc-exec: {url} does not exist. Merge a pull request with notebooks so the "
            "publish workflow creates it, or check doc_exec_branch."
        )
    return url, data
