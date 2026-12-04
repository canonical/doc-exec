# Architecture

doc-exec lets charm documentation show real command output without Read the Docs
running anything. CI executes the notebooks, a GitHub release carries the outputs, and
the Sphinx extension feeds them to myst-nb through jupyter-cache.

## Data flow

```mermaid
flowchart LR
  PR[Pull request] --> EX[execute-notebooks.yaml<br/>DOC_EXEC_MODE=execute]
  EX --> ART[(artifact<br/>executed-notebooks)]
  PR -- merge --> PUB[publish-notebooks.yaml]
  ART --> PUB
  PUB --> REL[(release doc-exec-&lt;branch&gt;<br/>executed-notebooks.zip + commit.txt)]
  REL --> RTD[Read the Docs build<br/>rtd mode]
  RTD --> JC[(jupyter-cache)] --> NB[myst-nb renders<br/>cached outputs]
```

A notebook whose code cells, kernel or cell metadata changed since the outputs were
published misses the cache and renders without outputs; prose-only edits keep them.
Nothing executes on Read the Docs.

## Modes

`mode.resolve_mode` reads `DOC_EXEC_MODE`; when it is unset, the mode is `rtd` if
`READTHEDOCS` is set and `off` otherwise. `mode.apply_config` then sets
`nb_execution_mode` (`off`, or `cache` for every other mode), so a
`-D nb_execution_mode=…` on the command line has no effect. See
[Modes](README.md#modes) for what each mode does.

## Modules

| Module | Responsibility |
|---|---|
| `extension` | Sphinx entry point: loads myst-nb, registers the config values and the output stylesheet, and on `builder-inited` seeds the cache for the current mode |
| `mode` | Picks the mode and applies the myst-nb settings it needs |
| `git` | Reads `owner/name` from the `origin` remote and the HEAD commit |
| `release` | Release tag rule, branch choice on Read the Docs, asset download, and polling until a release reaches a commit |
| `artifact` | Token-authenticated download of this commit's CI artifact (`artifact` mode) |
| `cache` | Seeds jupyter-cache from a zip of executed notebooks and reports which sources miss |
| `preflight` | Execute-mode checks: rejects notebooks committed with outputs or `mystnb` execution metadata, and ensures the kernels they need are installed (registering `bash`) |
| `prompts` | Marks where each shell command starts in rendered input cells, on `html-page-context` |

## Workflows

| Workflow | Trigger in the caller | What it does |
|---|---|---|
| `execute-notebooks.yaml` | pull request, schedule, dispatch | runs `setup-command`, then `build-command` with `DOC_EXEC_MODE=execute`; uploads the executed notebooks; outside pull requests, opens or comments on one failure issue per branch |
| `publish-notebooks.yaml` | push to a docs branch | finds the merged pull request, checks that merging left its notebooks unchanged, waits for its execute run, and replaces the branch's release |
| `dogfood-execute.yaml`, `dogfood-publish.yaml` | this repo | run both workflows on `example/docs`; `verify` rebuilds the example in `release` mode |
| `test.yaml` | this repo | ruff and pytest on Sphinx 7.4 and 8, plus the slow fresh-venv test |

Each job requests only the permissions it uses. Publish runs for one branch share the
concurrency group `doc-exec-publish-<ref>`: a running publish is never cancelled, but a
pending one can be replaced by a newer run.

## Contracts

- **Artifact:** `executed-notebooks`, holding each executed `.ipynb` at its path relative
  to the docs directory.
- **Release:** tag `doc-exec-<branch>` with `/` replaced by `-`, assets
  `executed-notebooks.zip` (the same layout) and `commit.txt` (the merge commit).
- **Publish output:** `published` is `true` only when the release step replaced the
  release.

## Decisions

- **Read the Docs fails open.** In `rtd` mode, an error while finding, downloading or
  seeding the published outputs is logged, and the notebooks render without outputs.
  Local `release` and `artifact` previews fail loudly instead.
- **Publish trusts only a merged pull request whose merge commit is the pushed commit.**
  It finds the pull request from the commit, or from a `#N` in the commit subject, and
  skips the publish if that pull request was merged as a different commit.
- **Publish fails if merging changed a notebook.** The outputs come from the pull
  request's head, so they would not match a merge commit whose notebooks differ.
- **The tag lookup proceeds only on HTTP 404.** Any other error stops the publish
  rather than replacing a release it could not read.
- **A release only moves forward.** Publish skips the replacement unless the pushed
  commit is ahead of, or identical to, the commit the current release tag points to.
- **Execute runs notebooks serially.** This keeps Juju models and ports from colliding.
- **Command prompts are empty spans drawn by CSS.** The copy button and text
  selection skip generated content, so copied commands never include `$`, whatever
  the theme's copy-button settings are.
