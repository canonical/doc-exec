# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

import sys

import pytest
from helpers import executed_copy, make_notebook, write_notebook
from jupyter_client.kernelspec import KernelSpecManager
from sphinx.errors import ExtensionError

from doc_exec import preflight


def _write(tmp_path, nb):
    write_notebook(tmp_path / "how-to" / "t.ipynb", nb)
    return ["how-to/t.ipynb"]


def test_check_sources_returns_kernels(tmp_path):
    notebooks = _write(tmp_path, make_notebook("echo hi", kernel="bash"))
    assert preflight.check_sources(tmp_path, notebooks) == {"bash"}


def test_check_sources_rejects_stored_outputs(tmp_path):
    notebooks = _write(tmp_path, executed_copy(make_notebook("print(1)"), "1\n"))
    with pytest.raises(ExtensionError, match="how-to/t.ipynb: clear its stored outputs"):
        preflight.check_sources(tmp_path, notebooks)


def test_check_sources_rejects_execution_metadata(tmp_path):
    nb = make_notebook("print(1)")
    nb.metadata["mystnb"] = {"execution_mode": "force"}
    notebooks = _write(tmp_path, nb)
    with pytest.raises(ExtensionError, match="execution_mode"):
        preflight.check_sources(tmp_path, notebooks)


def test_ensure_kernels_registers_bash_into_the_prefix(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    manager = KernelSpecManager(kernel_dirs=[str(tmp_path / "none")])
    preflight.ensure_kernels({"bash"}, manager)
    assert (tmp_path / "share" / "jupyter" / "kernels" / "bash" / "kernel.json").exists()


def test_ensure_kernels_names_the_missing_package(tmp_path):
    manager = KernelSpecManager(kernel_dirs=[str(tmp_path / "none")])
    with pytest.raises(ExtensionError, match="'ir'"):
        preflight.ensure_kernels({"ir"}, manager)


def test_ensure_kernels_leaves_installed_kernels_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "prefix", str(tmp_path))

    class Present:
        def get_kernel_spec(self, name):
            return object()

    preflight.ensure_kernels({"bash", "python3"}, Present())
    assert not (tmp_path / "share").exists()
