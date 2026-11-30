# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Execute-mode checks that keep Read the Docs from ever needing a kernel."""

from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import nbformat
from bash_kernel.install import install_my_kernel_spec
from jupyter_client.kernelspec import KernelSpecManager, NoSuchKernel
from sphinx.errors import ExtensionError

KERNEL_PACKAGES = {"python3": "ipykernel", "bash": "bash_kernel"}


def check_sources(srcdir: Path, notebooks: Iterable[str]) -> set[str]:
    """Reject notebooks RTD could execute or render stale; return their kernel names."""
    problems = []
    kernels = set()
    for rel in notebooks:
        nb = nbformat.read(srcdir / rel, as_version=4)
        kernels.add(nb.metadata.get("kernelspec", {}).get("name", "python3"))
        keys = sorted(k for k in nb.metadata.get("mystnb", {}) if k.startswith("execution_"))
        if keys:
            problems.append(f"{rel}: remove mystnb metadata {', '.join(keys)}")
        if any(cell.get("outputs") for cell in nb.cells if cell.cell_type == "code"):
            problems.append(f"{rel}: clear its stored outputs before committing")
    if problems:
        raise ExtensionError("doc-exec: " + "; ".join(problems))
    return kernels


def ensure_kernels(kernels: Iterable[str], manager: Any = None) -> None:
    """Register the bash kernelspec into the active environment; fail on other gaps."""
    manager = manager or KernelSpecManager()
    for name in sorted(kernels):
        try:
            manager.get_kernel_spec(name)
        except NoSuchKernel:
            if name != "bash":
                package = KERNEL_PACKAGES.get(name, f"the package that provides {name!r}")
                raise ExtensionError(
                    f"doc-exec: no Jupyter kernel named {name!r}; install {package} "
                    "in the docs environment"
                ) from None
            install_my_kernel_spec(user=False, prefix=sys.prefix)
