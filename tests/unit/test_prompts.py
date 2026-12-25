# Copyright 2026 Canonical Ltd.
# See LICENSE file for licensing details.

import pytest

from doc_exec import prompts

PROMPT = prompts.PROMPT


def cell(code: str, language: str = "bash") -> str:
    return (
        '<div class="cell_input docutils container">\n'
        f'<div class="highlight-{language} notranslate"><div class="highlight"><pre>'
        f"<span></span>{code}</pre></div>\n</div>\n</div>\n"
    )


def prompted(code: str) -> list[bool]:
    body = prompts.add_prompts(cell(code))
    pre = body.split("<pre>", 1)[1].split("</pre>", 1)[0]
    return [PROMPT in line for line in pre.split("\n")[:-1]]


@pytest.mark.parametrize(
    "code, expected",
    [
        ("ls\n", [True]),
        ("ls\npwd\n", [True, True]),
        ("juju deploy wordpress-k8s \\\n  --trust\njuju status\n", [True, False, True]),
        ("echo 'one\ntwo'\nls\n", [True, False, True]),
        ("cat &lt;&lt;EOF &gt; f\nhello\nEOF\nls\n", [True, False, False, True]),
        ("cat &lt;&lt;-'EOF'\n\thello\n\tEOF\nls\n", [True, False, False, True]),
        ("cat &lt;&lt;&lt; 'word'\nls\n", [True, True]),
        ("make build &amp;&amp;\n  make test\nls |\n  wc -l\n", [True, False, True, False]),
        ("# set up\n\nls # don't\npwd\n", [False, False, True, True]),
        ('<span class="nb">echo</span> <span class="s2">&quot;a\nb&quot;</span>\n', [True, False]),
        ("cat &lt;&lt;\\EOF\nhello\nEOF\nls\n", [True, False, False, True]),
        ("cat &lt;&lt;- EOF\n\thello\n\tEOF\nls\n", [True, False, False, True]),
        ("echo '&lt;&lt;EOF'\nls\n", [True, True]),
        ("echo &quot;&lt;&lt;EOF&quot;\nls\n", [True, True]),
        ("echo $((1&lt;&lt;bits))\nls\n", [True, True]),
        ("ls # trailing \\\npwd\n", [True, True]),
        ("curl example.com/#top \\\n  -L\nls\n", [True, False, True]),
        ("echo $'it\\'s'\nls\n", [True, True]),
        ("ls |&amp;\n  wc -l\n", [True, False]),
    ],
    ids=[
        "single",
        "two-commands",
        "backslash",
        "open-quote",
        "heredoc",
        "heredoc-dash-quoted",
        "herestring",
        "trailing-operators",
        "comments-and-blanks",
        "markup",
        "heredoc-backslash-delimiter",
        "heredoc-dash-spaced",
        "heredoc-in-single-quotes",
        "heredoc-in-double-quotes",
        "arithmetic-shift",
        "backslash-in-comment",
        "hash-inside-word",
        "ansi-c-quote",
        "pipe-both",
    ],
)
def test_prompts_mark_only_command_starts(code, expected):
    assert prompted(code) == expected


def test_prompt_is_inserted_at_line_start():
    body = prompts.add_prompts(cell("ls\npwd\n"))
    assert f"<pre>{PROMPT}<span></span>ls\n{PROMPT}pwd\n</pre>" in body


@pytest.mark.parametrize("language", ["python", "ipython3", "myst-ansi"])
def test_other_languages_are_unchanged(language):
    body = cell("print(1)\n", language)
    assert prompts.add_prompts(body) == body


def test_outputs_are_unchanged():
    body = (
        '<div class="cell_output docutils container">\n'
        '<div class="output stream highlight-bash notranslate"><div class="highlight"><pre>'
        "<span></span>hello\n</pre></div>\n</div>\n</div>\n"
    )
    assert prompts.add_prompts(body) == body
