# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""In-process sphinx-build scenarios for every mode."""

import myst_nb.core.execute.cache as myst_cache
import pytest
from helpers import REPO, build, executed_copy, make_notebook, make_project, page, zip_bytes

from doc_exec import prompts, release

# Parallel in-process builds fork while the http_server thread is running.
pytestmark = pytest.mark.filterwarnings(
    "ignore:This process .* is multi-threaded, use of fork:DeprecationWarning"
)


@pytest.fixture
def kernel_starts(monkeypatch):
    calls = []

    def refuse(*args, **kwargs):
        calls.append(args)
        raise RuntimeError("doc-exec test: a kernel was started")

    monkeypatch.setattr(myst_cache, "single_nb_execution", refuse)
    return calls


@pytest.fixture
def published(http_server, monkeypatch):
    monkeypatch.setattr(release, "GITHUB_URL", http_server.base)

    def publish(members, branch="main", commit=None):
        prefix = f"/{REPO}/releases/download/{release.release_tag(branch)}"
        http_server.routes[f"{prefix}/{release.ZIP_ASSET}"] = (200, {}, zip_bytes(members))
        if commit:
            body = f"{commit}\n".encode()
            http_server.routes[f"{prefix}/{release.COMMIT_ASSET}"] = (200, {}, body)

    return publish


@pytest.fixture
def rtd_pr_build(monkeypatch):
    monkeypatch.setenv("READTHEDOCS", "True")
    monkeypatch.setenv("READTHEDOCS_VERSION_TYPE", "external")


def tutorial(code="print('hello')", **kwargs):
    return make_notebook(code, title="Tutorial", **kwargs)


@pytest.mark.parametrize(
    "extensions", [("doc_exec", "canonical_sphinx"), ("canonical_sphinx", "doc_exec")]
)
def test_shim_works_in_either_extension_order(tmp_path, extensions):
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()}, extensions=extensions)
    assert build(src) == 0


def test_rtd_renders_published_outputs_without_a_kernel(
    tmp_path, rtd_pr_build, published, kernel_starts
):
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()})
    published({"tutorial.ipynb": executed_copy(tutorial(), "published-output\n")})
    assert build(src) == 0
    assert "published-output" in page(src, "tutorial")
    assert kernel_starts == []


@pytest.mark.parametrize(
    "source",
    [tutorial("print('changed')"), tutorial(tags=("doc-exec-test",))],
    ids=["code", "tag"],
)
def test_rtd_drifted_notebook_renders_without_outputs(
    tmp_path, rtd_pr_build, published, kernel_starts, source
):
    src = make_project(tmp_path, {"tutorial.ipynb": source})
    published({"tutorial.ipynb": executed_copy(tutorial(), "published-output\n")})
    assert build(src) == 0
    assert "published-output" not in page(src, "tutorial")
    assert kernel_starts == []


def test_rtd_only_the_drifted_notebook_loses_outputs(
    tmp_path, rtd_pr_build, published, kernel_starts
):
    top = make_notebook("print('top')", title="Top")
    nested = make_notebook("print('nested')", title="Nested")
    src = make_project(
        tmp_path,
        {"tutorial.ipynb": top, "how-to/tutorial.ipynb": make_notebook("print(2)", title="N")},
    )
    published(
        {
            "tutorial.ipynb": executed_copy(top, "top-output\n"),
            "how-to/tutorial.ipynb": executed_copy(nested, "nested-output\n"),
        }
    )
    assert build(src) == 0
    assert "top-output" in page(src, "tutorial")
    assert "nested-output" not in page(src, "how-to/tutorial")
    assert kernel_starts == []


def test_rtd_branch_build_uses_its_branch_release(tmp_path, monkeypatch, published, kernel_starts):
    monkeypatch.setenv("READTHEDOCS", "True")
    monkeypatch.setenv("READTHEDOCS_VERSION_TYPE", "branch")
    monkeypatch.setenv("READTHEDOCS_GIT_IDENTIFIER", "track/1")
    monkeypatch.setenv("READTHEDOCS_GIT_COMMIT_HASH", "abc123")
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()})
    published(
        {"tutorial.ipynb": executed_copy(tutorial(), "track-output\n")},
        branch="track/1",
        commit="abc123",
    )
    assert build(src) == 0
    assert "track-output" in page(src, "tutorial")


def test_rtd_without_a_release_still_builds(tmp_path, rtd_pr_build, published, kernel_starts):
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()})
    assert build(src) == 0
    assert kernel_starts == []


def test_rtd_overrides_an_old_makefile_flag(tmp_path, rtd_pr_build, published, kernel_starts):
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()})
    published({"tutorial.ipynb": executed_copy(tutorial(), "published-output\n")})
    assert build(src, "-D", "nb_execution_mode=off") == 0
    assert "published-output" in page(src, "tutorial")


def test_rtd_cold_cache_with_parallel_readers(tmp_path, rtd_pr_build, published):
    notebooks = {
        f"nb{i}.ipynb": make_notebook(f"print({i})", title=f"Notebook {i}") for i in range(6)
    }
    src = make_project(tmp_path, notebooks)
    published({rel: executed_copy(nb, f"output-{rel}\n") for rel, nb in notebooks.items()})
    assert build(src, "-j", "8") == 0
    for rel in notebooks:
        assert f"output-{rel}" in page(src, rel.removesuffix(".ipynb"))


def test_off_mode_makes_no_requests_and_executes_nothing(
    tmp_path, published, http_server, kernel_starts
):
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()})
    assert build(src) == 0
    assert http_server.requests == []
    assert kernel_starts == []
    assert (src / "jupyter_execute" / ".gitignore").read_text().endswith("*\n")
    assert (src / ".jupyter_cache" / ".gitignore").exists()


def test_release_mode_renders_then_reuses_the_cache(
    tmp_path, monkeypatch, published, http_server, kernel_starts
):
    monkeypatch.setenv("DOC_EXEC_MODE", "release")
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial()})
    published({"tutorial.ipynb": executed_copy(tutorial(), "published-output\n")})
    assert build(src) == 0
    assert "published-output" in page(src, "tutorial")
    http_server.requests.clear()
    assert build(src) == 0
    assert http_server.requests == []


def test_release_mode_fails_loudly_on_drift(
    tmp_path, monkeypatch, published, kernel_starts, capsys
):
    monkeypatch.setenv("DOC_EXEC_MODE", "release")
    src = make_project(tmp_path, {"tutorial.ipynb": tutorial("print('changed')")})
    published({"tutorial.ipynb": executed_copy(tutorial(), "published-output\n")})
    assert build(src) != 0
    assert "do not match" in capsys.readouterr().err


TIMED = """\
import pathlib, time
log = pathlib.Path({log!r})
with log.open("a") as f: f.write(f"start {name} {{time.time()}}\\n")
time.sleep(2)
with log.open("a") as f: f.write(f"end {name} {{time.time()}}\\n")
print("ran {name}")
"""


def test_execute_mode_runs_notebooks_one_at_a_time(tmp_path, monkeypatch):
    monkeypatch.setenv("DOC_EXEC_MODE", "execute")
    log = tmp_path / "exec.log"
    notebooks = {
        f"{name}.ipynb": make_notebook(TIMED.format(log=str(log), name=name), title=name)
        for name in ("first", "second")
    }
    src = make_project(tmp_path, notebooks, pages=4)
    assert build(src, "-j", "4") == 0
    lines = sorted(log.read_text().splitlines(), key=lambda line: float(line.split()[2]))
    assert [line.split()[0] for line in lines] == ["start", "end", "start", "end"]
    assert "ran first" in page(src, "first")
    assert (src / "jupyter_execute" / "first.ipynb").exists()


def test_execute_mode_rejects_stored_outputs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DOC_EXEC_MODE", "execute")
    src = make_project(tmp_path, {"tutorial.ipynb": executed_copy(tutorial(), "stale\n")})
    assert build(src) != 0
    assert "clear its stored outputs" in capsys.readouterr().err


@pytest.mark.parametrize("extensions", [("doc_exec",), ("doc_exec", "canonical_sphinx")])
def test_output_style_is_on_by_default(tmp_path, kernel_starts, extensions):
    nb = make_notebook("ls\npwd", title="Tutorial", kernel="bash")
    src = make_project(tmp_path, {"tutorial.ipynb": nb}, extensions=extensions)
    assert build(src) == 0
    html = page(src, "tutorial")
    assert "_static/doc-exec.css" in html
    assert html.count(prompts.PROMPT) == 2
    assert (src / "_build" / "_static" / "doc-exec.css").exists()


def test_hidden_input_cells_get_prompts(tmp_path, kernel_starts):
    nb = make_notebook("ls", title="Tutorial", kernel="bash", tags=("hide-input",))
    src = make_project(tmp_path, {"tutorial.ipynb": nb})
    assert build(src) == 0
    html = page(src, "tutorial")
    assert "<details" in html
    assert html.count(prompts.PROMPT) == 1


def test_output_style_can_be_turned_off(tmp_path, kernel_starts):
    nb = make_notebook("ls\npwd", title="Tutorial", kernel="bash")
    src = make_project(tmp_path, {"tutorial.ipynb": nb})
    assert build(src, "-D", "doc_exec_output_style=0") == 0
    html = page(src, "tutorial")
    assert "doc-exec.css" not in html
    assert prompts.PROMPT not in html
