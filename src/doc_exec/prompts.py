# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

"""Mark where each shell command starts in rendered notebook input cells."""

from __future__ import annotations

import html
import re
import shlex

# Empty so copying the code never includes it; the stylesheet draws the "$".
PROMPT = '<span class="doc-exec-prompt" aria-hidden="true"></span>'
SHELLS = ("bash", "sh", "shell", "zsh")
_CELL = re.compile(
    r'(<div class="cell_input[^"]*">\s*'
    rf'<div class="highlight-(?:{"|".join(SHELLS)})(?:\s[^"]*)?">'
    r'<div class="highlight"><pre>)(.*?)(</pre>)',
    re.DOTALL,
)
_TAG = re.compile(r"<[^>]*>")
_HEREDOC = re.compile(r"(?<!<)<<(?!<)(-?)\s*(['\"]?)(\w+)\2")
_OPERATORS = ("|", "&&", "||")


def add_prompts(body: str) -> str:
    """Prefix each command line of shell input cells in rendered HTML with a prompt."""
    return _CELL.sub(lambda m: m[1] + _prompt(m[2]) + m[3], body)


def _prompt(code: str) -> str:
    lines = code.split("\n")
    texts = [html.unescape(_TAG.sub("", line)) for line in lines]
    starts = _command_starts(texts)
    return "\n".join(
        PROMPT + line if start else line for line, start in zip(lines, starts, strict=True)
    )


def _command_starts(texts: list[str]) -> list[bool]:
    starts = []
    command = ""
    heredoc: tuple[str, bool] | None = None
    for text in texts:
        if heredoc:
            starts.append(False)
            if (text.lstrip("\t") if heredoc[1] else text) == heredoc[0]:
                heredoc = None
            continue
        stripped = text.strip()
        if not command and (not stripped or stripped.startswith("#")):
            starts.append(False)
            continue
        starts.append(not command)
        command += text + "\n"
        if _incomplete(command):
            continue
        if match := _HEREDOC.search(command):
            heredoc = (match[3], bool(match[1]))
        command = ""
    return starts


def _incomplete(command: str) -> bool:
    if command.rstrip("\n").endswith("\\"):
        return True
    try:
        tokens = list(shlex.shlex(command, posix=True, punctuation_chars=True))
    except ValueError:  # an unclosed quote
        return True
    return bool(tokens) and tokens[-1] in _OPERATORS
