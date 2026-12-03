# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

from types import SimpleNamespace

import pytest
from myst_nb.core.config import NbParserConfig
from sphinx.errors import ConfigError

from doc_exec import mode


@pytest.mark.parametrize(
    ("environ", "expected"),
    [
        ({}, "off"),
        ({"READTHEDOCS": "True"}, "rtd"),
        ({"DOC_EXEC_MODE": "execute"}, "execute"),
        ({"DOC_EXEC_MODE": "release", "READTHEDOCS": "True"}, "release"),
        ({"DOC_EXEC_MODE": "off", "READTHEDOCS": "True"}, "off"),
        ({"DOC_EXEC_MODE": "rtd"}, "rtd"),
        ({"DOC_EXEC_MODE": "artifact"}, "artifact"),
    ],
)
def test_resolve_mode(environ, expected):
    assert mode.resolve_mode(environ) == expected


def test_resolve_mode_rejects_unknown_value():
    with pytest.raises(ConfigError, match="DOC_EXEC_MODE='exec'"):
        mode.resolve_mode({"DOC_EXEC_MODE": "exec"})


def test_defaults_match_myst_nb():
    fields = NbParserConfig.__dataclass_fields__
    for name, (default, _) in mode.MYST_NB_SETTINGS.items():
        assert fields[name.removeprefix("nb_")].default == default, name


def _config(**overrides):
    values = {name: default for name, (default, _) in mode.MYST_NB_SETTINGS.items()}
    values |= {"nb_execution_mode": "off", "exclude_patterns": ["_build"]}
    return SimpleNamespace(**(values | overrides))


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("off", "off"),
        ("rtd", "cache"),
        ("execute", "cache"),
        ("release", "cache"),
        ("artifact", "cache"),
    ],
)
def test_apply_config_sets_execution_mode(name, expected):
    config = _config(nb_execution_mode="force")
    mode.apply_config(config, name)
    assert config.nb_execution_mode == expected


def test_apply_config_applies_settings_still_at_default():
    config = _config()
    mode.apply_config(config, "off")
    assert config.nb_execution_timeout == 3600
    assert config.nb_execution_raise_on_error is True
    assert config.nb_execution_show_tb is True
    assert config.nb_merge_streams is True


def test_apply_config_keeps_charm_overrides():
    config = _config(nb_execution_timeout=600)
    mode.apply_config(config, "execute")
    assert config.nb_execution_timeout == 600


def test_apply_config_adds_generated_dirs_once():
    config = _config(exclude_patterns=["_build", "jupyter_execute"])
    mode.apply_config(config, "off")
    assert config.exclude_patterns == ["_build", "jupyter_execute", ".jupyter_cache"]


@pytest.mark.parametrize(("name", "expected"), [("execute", False), ("rtd", True), ("off", True)])
def test_apply_config_disables_llms_txt_only_when_executing(name, expected):
    config = _config(llms_txt_enabled=True)
    mode.apply_config(config, name)
    assert config.llms_txt_enabled is expected


def test_apply_config_without_sphinx_llm():
    config = _config()
    mode.apply_config(config, "execute")
    assert not hasattr(config, "llms_txt_enabled")
