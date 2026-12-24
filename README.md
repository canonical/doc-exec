# doc-exec

Render CI-executed Jupyter notebooks in Sphinx documentation on Read the Docs.

See [ARCHITECTURE.md](ARCHITECTURE.md) for how it works and
[CONTRIBUTING.md](CONTRIBUTING.md) to develop it.
Agents can onboard a charm with [skills/onboard-charm](skills/onboard-charm/SKILL.md).

CI executes every notebook on each pull request. Merging publishes those outputs to
a GitHub release for the target branch. Read the Docs downloads them, checks that
they still match the source, and renders them without running anything.

## Quick start

1. Add to `docs/requirements.txt`:

   ```text
   doc-exec @ git+https://github.com/canonical/doc-exec@v0.3.0
   ```

2. Add `"doc_exec"` to `extensions` in `docs/conf.py`. Do not list `myst_nb`; doc-exec
   loads it. Set `doc_exec_execute_workflow = "execute_tutorial_notebook.yaml"`, the
   file name of the execute caller in step 3. If the docs branch is not `main`, also set
   `doc_exec_branch = "<branch>"`.

3. Add two workflows:

   ```yaml
   # .github/workflows/execute_tutorial_notebook.yaml
   on:
     pull_request:
     schedule:
       - cron: "0 3 * * 1"
     workflow_dispatch:
   jobs:
     execute:
       permissions:
         contents: read
         issues: write
       uses: canonical/doc-exec/.github/workflows/execute-notebooks.yaml@v0.3.0
   ```

   ```yaml
   # .github/workflows/publish_tutorial_notebook.yaml
   on:
     push:
       branches: [main]   # list every branch that publishes
     workflow_dispatch:
   jobs:
     publish:
       permissions:
         contents: write
         actions: read
         pull-requests: read
       uses: canonical/doc-exec/.github/workflows/publish-notebooks.yaml@v0.3.0
       with:
         execute-workflow-file: execute_tutorial_notebook.yaml
   ```

   Keep the workflow tag and the `requirements.txt` tag the same.

4. Add notebooks anywhere under `docs/` as `.ipynb` files, without outputs.

## Workflows

The execute workflow builds the docs with `DOC_EXEC_MODE=execute` and uploads the
executed notebooks as the `executed-notebooks` artifact. Its `execute` job needs
`contents: read`. Its `alert` job needs `issues: write`; on a failure outside a
pull request it opens an issue or comments on the open one. A reusable workflow's
jobs can only narrow the caller's permissions, so the caller must grant both.

Set `setup-command` to prepare the runner before the build, for steps a reader of the
notebook does not run, such as packing the charm. It runs from the repository root:

```yaml
    uses: canonical/doc-exec/.github/workflows/execute-notebooks.yaml@v0.3.0
    with:
      setup-command: sudo snap install concierge --classic && sudo concierge prepare -p microk8s
```

The publish workflow packages the artifact of the merged pull request and replaces
the branch's release. It publishes only when:

- the pushed commit is the merge commit of a merged pull request,
- its notebooks are identical to those at the pull request's head commit, and
- the execute workflow succeeded for that head commit.

If another pull request changed a notebook after this one branched, the publish fails
rather than publishing outputs that don't match. Require pull requests to be up to date
before merging to avoid this.

It waits up to `wait-timeout` seconds (default 900) for the execute run to finish.
Publish runs for one branch run one at a time. A run does not replace the release
if the release holds a commit that the pushed commit does not follow.

## Modes

`DOC_EXEC_MODE` selects what a build does. Set it on the command line, for example
`make html DOC_EXEC_MODE=release`.

| Mode | Default when | What it does |
|---|---|---|
| `off` | neither variable is set | renders notebooks without outputs and executes nothing |
| `rtd` | `READTHEDOCS` is set | renders the published outputs; a notebook that changed renders without outputs |
| `execute` | set by the execute workflow | executes every notebook, one at a time; the build fails on any error |
| `release` | never | renders the published outputs for `doc_exec_branch`; fails if a notebook changed |
| `artifact` | never | renders this commit's CI outputs (needs `GITHUB_TOKEN` or `GH_TOKEN`); falls back to the release if the commit has no successful execute run |

## Previewing outputs locally

```console
$ make html DOC_EXEC_MODE=release
$ GITHUB_TOKEN=$(gh auth token) make run DOC_EXEC_MODE=artifact
```

Until your Copier template includes the fix, `make run` needs
`SPHINX_AUTOBUILD_OPTS="-D llms_txt_enabled=0 --ignore jupyter_execute --ignore .jupyter_cache"`
on the command line to avoid a rebuild loop.

## Writing notebooks

- Commit notebooks with their outputs cleared. The execute workflow fails otherwise.
- bash_kernel reports only the exit status of the last command in a cell. Put each
  command that can fail in its own cell, or chain commands with `&&`.
- Give each notebook its own Juju model.
- Do not set `mystnb` `execution_*` metadata in a notebook. doc-exec controls
  execution.

## Output style

So readers copy commands rather than outputs, doc-exec styles rendered notebooks:

- Each cell's output sits in a box titled "Output", drawn like a theme admonition
  such as a note, in smaller text, scrolling after 20 em, with no copy button.
- Each command in a `bash`, `sh`, `shell` or `zsh` input cell starts with a `$`
  prompt. Lines that continue a command (after a trailing `\`, `|`, `&&` or `||`,
  inside an open quote, or inside a heredoc) get none. The prompt is drawn by CSS,
  so neither the copy button nor a text selection copies it. Lines inside a loop
  or other compound command each get a prompt.
- Under Ulwazi, input cells look like the theme's other code blocks, so they
  follow its light and dark themes.

Set `doc_exec_output_style = False` to turn all of this off.

## Branches and tracks

Each branch that publishes has its own release, `doc-exec-<branch>` with `/` replaced
by `-`. On each docs branch other than `main`, set `doc_exec_branch` to that branch
and add it to the publish workflow's `branches`. GitHub runs schedules only on the
default branch, so test another track from the scheduled caller with a matrix that
passes `ref: <branch>` to the execute workflow.

## Configuration

| Value | Default | Meaning |
|---|---|---|
| `doc_exec_repo` | parsed from the `origin` remote | `owner/name` |
| `doc_exec_branch` | `"main"` | branch whose release pull request builds and previews use |
| `doc_exec_wait_timeout` | `180` | seconds an RTD branch build waits for that branch's release to reach the build's commit |
| `doc_exec_execute_workflow` | `"execute-notebooks.yaml"` | execute caller file name, for `artifact` mode |
| `doc_exec_output_style` | `True` | style outputs and add command prompts; see [Output style](#output-style) |

doc-exec sets `nb_execution_timeout = 3600`, `nb_execution_raise_on_error`,
`nb_execution_show_tb` and `nb_merge_streams` unless `conf.py` already sets them to
something other than myst-nb's default. In `execute` mode it also sets
`llms_txt_enabled = False` when sphinx-llm is loaded, because sphinx-llm's markdown
sub-build would run every notebook again.

## Limitations

- Two notebooks with identical code, kernel and cell metadata share one cache record.
- `nb_kernel_rgx_aliases` is not supported.
- MyST text notebooks (`.md` with a kernel) are not supported.
- Public GitHub repositories only.
