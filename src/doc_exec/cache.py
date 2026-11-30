# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Seed jupyter-cache from published notebooks and check that the sources hit."""

from __future__ import annotations

import glob
import io
import zipfile
from collections.abc import Iterable
from pathlib import Path

import nbformat
from jupyter_cache import get_cache
from jupyter_cache.base import CacheBundleIn, JupyterCacheAbstract
from sphinx.util.matching import get_matching_files

GITIGNORE = "# Created by doc-exec\n*\n"


def cache_dir(configured: str, outdir: str | Path) -> Path:
    """Return the jupyter-cache path myst-nb will use."""
    return Path(configured) if configured else Path(outdir).parent / ".jupyter_cache"


def ensure_ignored_dir(path: Path) -> None:
    """Create path with a catch-all .gitignore, without touching an existing one."""
    path.mkdir(parents=True, exist_ok=True)
    gitignore = path / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE)


def init_db(path: Path) -> None:
    """Create the cache database before parallel readers race on its schema."""
    get_cache(str(path)).list_cache_records()


def find_notebooks(srcdir: Path, exclude_patterns: Iterable[str]) -> list[str]:
    """Return every source notebook as a POSIX path relative to srcdir."""
    found = get_matching_files(
        srcdir, include_patterns=["**.ipynb"], exclude_patterns=exclude_patterns
    )
    return sorted(found)


def read_zip(data: bytes) -> dict[str, bytes]:
    """Return the zip's notebooks by relative path, read in memory."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return {
            name.removeprefix("./"): archive.read(name)
            for name in archive.namelist()
            if name.endswith(".ipynb")
        }


def _hits(store: JupyterCacheAbstract, source: Path) -> bool:
    try:
        store.match_cache_notebook(nbformat.read(source, as_version=4))
    except KeyError:
        return False
    return True


def seed(
    path: Path, srcdir: Path, notebooks: Iterable[str], members: dict[str, bytes]
) -> dict[str, str]:
    """Cache each published notebook; return {notebook: reason} for those that miss."""
    store = get_cache(str(path))
    misses = {}
    for rel in notebooks:
        source = srcdir / rel
        member = members.get(rel)
        if member is None:
            misses[rel] = "no executed copy was published"
            continue
        try:
            executed = nbformat.reads(member.decode(), as_version=4)
            store.cache_notebook_bundle(
                CacheBundleIn(executed, str(source)), check_validity=False, overwrite=True
            )
        except Exception as exc:
            misses[rel] = f"the published copy could not be cached: {exc}"
            continue
        if not _hits(store, source):
            misses[rel] = (
                "its code, kernel or cell metadata changed since the outputs were published"
            )
    return misses


def all_hit(path: Path, srcdir: Path, notebooks: Iterable[str]) -> bool:
    """Return True if the cache already holds outputs for every source notebook."""
    store = get_cache(str(path))
    return all(_hits(store, srcdir / rel) for rel in notebooks)


def exclusion_patterns(srcdir: Path, notebooks: Iterable[str]) -> list[str]:
    """Return absolute, escaped patterns that match exactly these notebooks."""
    return [glob.escape((srcdir / rel).as_posix()) for rel in notebooks]
