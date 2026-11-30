# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Build notebooks, zips and throwaway Sphinx projects for tests."""

from __future__ import annotations

import copy
import io
import zipfile
from pathlib import Path

import nbformat
from sphinx.cmd.build import build_main

REPO = "example/repo"


def make_notebook(
    code: str, *, title: str = "Notebook", kernel: str = "python3", tags: tuple[str, ...] = ()
) -> nbformat.NotebookNode:
    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {
        "name": kernel,
        "display_name": kernel,
        "language": "bash" if kernel == "bash" else "python",
    }
    metadata = {"tags": list(tags)} if tags else {}
    nb.cells = [
        nbformat.v4.new_markdown_cell(f"# {title}"),
        nbformat.v4.new_code_cell(code, metadata=metadata),
    ]
    return nb


def executed_copy(nb: nbformat.NotebookNode, text: str) -> nbformat.NotebookNode:
    executed = copy.deepcopy(nb)
    for cell in executed.cells:
        if cell.cell_type == "code":
            cell.outputs = [nbformat.v4.new_output("stream", name="stdout", text=text)]
            cell.execution_count = 1
    return executed


def write_notebook(path: Path, nb: nbformat.NotebookNode) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, path)


def zip_bytes(members: dict[str, nbformat.NotebookNode | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in members.items():
            data = content if isinstance(content, bytes) else nbformat.writes(content)
            archive.writestr(name, data)
    return buffer.getvalue()


def make_project(
    root: Path,
    notebooks: dict[str, nbformat.NotebookNode],
    *,
    extensions: tuple[str, ...] = ("doc_exec",),
    pages: int = 0,
) -> Path:
    src = root / "docs"
    src.mkdir()
    conf = (
        f"extensions = {list(extensions)!r}\n"
        "exclude_patterns = ['_build', '_dev']\n"
        f"doc_exec_repo = {REPO!r}\n"
    )
    if "canonical_sphinx" in extensions:
        # canonical-sphinx mutates these in place; Sphinx's defaults are shared across builds.
        conf += (
            "templates_path, html_static_path, html_css_files, html_js_files = [], [], [], []\n"
            "html_context, html_theme_options = {}, {}\n"
        )
    (src / "conf.py").write_text(conf)
    docnames = [rel.removesuffix(".ipynb") for rel in notebooks]
    docnames += [f"page{i}" for i in range(pages)]
    toctree = "\n".join(docnames)
    (src / "index.md").write_text(f"# Index\n\n```{{toctree}}\n{toctree}\n```\n")
    for i in range(pages):
        (src / f"page{i}.md").write_text(f"# Page {i}\n")
    for rel, nb in notebooks.items():
        write_notebook(src / rel, nb)
    return src


def build(src: Path, *extra: str) -> int:
    """Build like the template Makefile: dirhtml, -W --keep-going, -j auto."""
    args = ["-W", "--keep-going", "-b", "dirhtml", "-j", "auto"]
    args += ["-d", str(src / "_dev" / ".doctrees"), *extra, str(src), str(src / "_build")]
    return build_main(args)


def page(src: Path, docname: str) -> str:
    return (src / "_build" / docname / "index.html").read_text()
