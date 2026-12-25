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
# Quoted text and escapes are matched so that a "#" inside them is not read as a comment.
_LEXEME = re.compile(
    r"""(?P<ansi>\$'(?:\\.|[^'\\])*')|'[^']*'|"(?:\\.|[^"\\])*"|\\."""
    r"""|(?P<comment>(?:^|(?<=[\s;&|()<>]))#[^\n]*)""",
    re.DOTALL | re.MULTILINE,
)
_DELIMITER = re.compile(r"[A-Za-z_][\w.-]*")
_OPERATORS = ("|", "|&", "&&", "||")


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
        code = _LEXEME.sub(_simplify, command)
        tokens = _tokens(code)
        if tokens is None or code.rstrip("\n").endswith("\\"):
            continue
        if tokens and tokens[-1] in _OPERATORS:
            continue
        heredoc = _heredoc(tokens)
        command = ""
    return starts


def _simplify(match: re.Match[str]) -> str:
    """Drop comments, and empty ANSI-C quotes, which shlex cannot read."""
    if match["comment"]:
        return ""
    return "''" if match["ansi"] else match[0]


def _tokens(code: str) -> list[str] | None:
    """Split code into shell tokens, or return None on an unclosed quote."""
    lexer = shlex.shlex(code, posix=True, punctuation_chars=True)
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return None


def _heredoc(tokens: list[str]) -> tuple[str, bool] | None:
    """Return the delimiter of a heredoc and whether its lines may be tab-indented."""
    arithmetic = 0
    for index, part in enumerate(tokens):
        arithmetic += part.count("((") - part.count("))")
        if part != "<<" or arithmetic:
            continue
        word = "".join(tokens[index + 1 : index + 2])
        dash = word.startswith("-")
        if dash:
            word = word[1:] or "".join(tokens[index + 2 : index + 3])
        if _DELIMITER.fullmatch(word):
            return word, dash
    return None
