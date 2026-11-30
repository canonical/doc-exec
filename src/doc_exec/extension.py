# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Sphinx entry point for doc-exec."""

from __future__ import annotations

from importlib.metadata import version
from typing import Any

from sphinx.application import Sphinx


def setup(app: Sphinx) -> dict[str, Any]:
    """Register doc-exec with Sphinx."""
    return {"version": version("doc-exec"), "parallel_read_safe": True}
