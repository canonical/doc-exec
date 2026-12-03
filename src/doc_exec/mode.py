# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Choose the doc-exec mode and apply the myst-nb settings it needs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sphinx.errors import ConfigError

MODES = ("off", "rtd", "execute", "artifact", "release")
GENERATED_DIRS = ("jupyter_execute", ".jupyter_cache")
# name: (myst-nb default, doc-exec value); applied only while still at the default.
MYST_NB_SETTINGS = {
    "nb_execution_timeout": (30, 3600),
    "nb_execution_raise_on_error": (False, True),
    "nb_execution_show_tb": (False, True),
    "nb_merge_streams": (False, True),
}


def resolve_mode(environ: Mapping[str, str]) -> str:
    """Return the mode from DOC_EXEC_MODE, defaulting to rtd on Read the Docs, else off."""
    value = environ.get("DOC_EXEC_MODE", "")
    if not value:
        return "rtd" if environ.get("READTHEDOCS") else "off"
    if value not in MODES:
        raise ConfigError(f"DOC_EXEC_MODE={value!r} is not one of: {', '.join(MODES)}")
    return value


def apply_config(config: Any, mode: str) -> None:
    """Set nb_execution_mode, exclude generated dirs and apply the myst-nb settings."""
    config.nb_execution_mode = "off" if mode == "off" else "cache"
    missing = [d for d in GENERATED_DIRS if d not in config.exclude_patterns]
    config.exclude_patterns = [*config.exclude_patterns, *missing]
    for name, (default, value) in MYST_NB_SETTINGS.items():
        if getattr(config, name) == default:
            setattr(config, name, value)
    if mode == "execute" and hasattr(config, "llms_txt_enabled"):
        # sphinx-llm's markdown sub-build would execute every notebook a second time.
        config.llms_txt_enabled = False
