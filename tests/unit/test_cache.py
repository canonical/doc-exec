# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

from pathlib import Path, PurePosixPath

import pytest
from helpers import executed_copy, make_notebook, write_notebook, zip_bytes

from doc_exec import cache


def test_cache_dir():
    assert cache.cache_dir("/c", "/docs/_build") == Path("/c")
    assert cache.cache_dir("", "/docs/_build") == Path("/docs/.jupyter_cache")


def test_ensure_ignored_dir_writes_gitignore_only_when_absent(tmp_path):
    target = tmp_path / "jupyter_execute"
    cache.ensure_ignored_dir(target)
    assert (target / ".gitignore").read_text() == "# Created by doc-exec\n*\n"
    (target / ".gitignore").write_text("custom\n")
    cache.ensure_ignored_dir(target)
    assert (target / ".gitignore").read_text() == "custom\n"


def test_init_db(tmp_path):
    cache.ensure_ignored_dir(tmp_path / "c")
    cache.init_db(tmp_path / "c")
    assert (tmp_path / "c" / "global.db").exists()


def test_find_notebooks_honours_exclude_patterns(tmp_path):
    for rel in ["a.ipynb", "how-to/b.ipynb", "jupyter_execute/a.ipynb", ".venv/x.ipynb", "p.md"]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("{}")
    found = cache.find_notebooks(tmp_path, ["jupyter_execute", ".venv*"])
    assert found == ["a.ipynb", "how-to/b.ipynb"]


def test_read_zip_strips_leading_dot_slash():
    members = cache.read_zip(zip_bytes({"./a.ipynb": b"1", "how-to/b.ipynb": b"2", "x.txt": b""}))
    assert members == {"a.ipynb": b"1", "how-to/b.ipynb": b"2"}


SOURCE = make_notebook("print('hello')", title="Tutorial")


def _seed(tmp_path, source, members):
    srcdir = tmp_path / "docs"
    write_notebook(srcdir / "tutorial.ipynb", source)
    return srcdir, cache.seed(tmp_path / "c", srcdir, ["tutorial.ipynb"], members)


def _published(nb):
    return cache.read_zip(zip_bytes({"tutorial.ipynb": executed_copy(nb, "out\n")}))


def test_seed_hits_identical_notebook(tmp_path):
    srcdir, misses = _seed(tmp_path, SOURCE, _published(SOURCE))
    assert misses == {}
    assert cache.all_hit(tmp_path / "c", srcdir, ["tutorial.ipynb"])


@pytest.mark.parametrize(
    "source",
    [
        make_notebook("print('changed')", title="Tutorial"),
        make_notebook("print('hello')", title="Tutorial", tags=("hide-input",)),
        make_notebook("print('hello')", title="Tutorial", kernel="bash"),
    ],
    ids=["code", "tag", "kernel"],
)
def test_seed_misses_after_drift(tmp_path, source):
    srcdir, misses = _seed(tmp_path, source, _published(SOURCE))
    assert "changed since" in misses["tutorial.ipynb"]
    assert not cache.all_hit(tmp_path / "c", srcdir, ["tutorial.ipynb"])


def test_seed_reports_missing_member(tmp_path):
    _, misses = _seed(tmp_path, SOURCE, {})
    assert misses == {"tutorial.ipynb": "no executed copy was published"}


def test_seed_reports_unreadable_member(tmp_path):
    _, misses = _seed(tmp_path, SOURCE, {"tutorial.ipynb": b"not json"})
    assert misses["tutorial.ipynb"].startswith("the published copy could not be cached")


def test_all_hit_is_false_for_an_empty_cache(tmp_path):
    srcdir = tmp_path / "docs"
    write_notebook(srcdir / "tutorial.ipynb", SOURCE)
    assert not cache.all_hit(tmp_path / "c", srcdir, ["tutorial.ipynb"])


def test_exclusion_pattern_matches_only_that_notebook(tmp_path):
    srcdir = tmp_path / "do[c]s"
    [pattern] = cache.exclusion_patterns(srcdir, ["tutorial.ipynb"])
    assert PurePosixPath((srcdir / "tutorial.ipynb").as_posix()).match(pattern)
    assert not PurePosixPath((srcdir / "how-to/tutorial.ipynb").as_posix()).match(pattern)
