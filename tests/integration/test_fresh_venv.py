# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""A bash notebook executes in a fresh venv with no kernelspec registered beforehand."""

import os
import subprocess
from pathlib import Path

import pytest
from helpers import make_notebook, make_project

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.slow
def test_bash_notebook_executes_in_a_fresh_venv(tmp_path):
    venv = tmp_path / "venv"
    subprocess.run(["uv", "venv", "--python", "3.12", str(venv)], check=True)
    subprocess.run(
        ["uv", "pip", "install", "--python", str(venv / "bin" / "python"), str(ROOT)],
        check=True,
    )
    src = make_project(
        tmp_path, {"bash.ipynb": make_notebook("echo hello-from-bash", kernel="bash")}
    )
    env = {k: v for k, v in os.environ.items() if not k.startswith(("JUPYTER", "DOC_EXEC"))}
    env |= {"DOC_EXEC_MODE": "execute", "JUPYTER_DATA_DIR": str(tmp_path / "jupyter-data")}
    result = subprocess.run(
        [
            str(venv / "bin" / "sphinx-build"),
            "-W",
            "--keep-going",
            "-b",
            "dirhtml",
            str(src),
            str(src / "_build"),
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (venv / "share" / "jupyter" / "kernels" / "bash" / "kernel.json").exists()
    assert "hello-from-bash" in (src / "_build" / "bash" / "index.html").read_text()
