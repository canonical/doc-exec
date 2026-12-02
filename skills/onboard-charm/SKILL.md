---
name: onboard-charm
description: Use when adding CI-executed Jupyter notebooks to a charm's Sphinx documentation with doc-exec, when migrating a charm's own notebook execute/publish tooling to doc-exec, or when turning a charm tutorial with terminal blocks into an executed notebook.
---

# Onboard a charm to doc-exec

doc-exec runs a charm's documentation notebooks in CI, publishes the outputs to a
GitHub release, and renders them on Read the Docs. The doc-exec README, at the tag you
pin, is the reference for inputs, modes and configuration:
https://github.com/canonical/doc-exec/blob/<tag>/README.md. This skill says what to
change in the charm and in what order.

Use the latest doc-exec tag (`gh release list -R canonical/doc-exec` or
`git ls-remote --tags https://github.com/canonical/doc-exec`) as `<tag>` everywhere.

## 1. Assess

From the charm repository root:

```bash
ls docs/Makefile docs/conf.py docs/requirements.txt .readthedocs.yaml
find docs -name '*.ipynb' -not -path '*/.venv/*' -not -path '*/jupyter_execute/*'
ls docs/_extensions 2>/dev/null
grep -iln 'ipynb\|jupyter\|notebook' .github/workflows/*
grep -n 'with-exec\|with-artifact\|nb_execution_mode\|SPHINX_AUTOBUILD_OPTS ?=' docs/Makefile
gh release list --limit 20
```

Stop and ask the user if `docs/Makefile` or `docs/conf.py` is missing; doc-exec
expects the Canonical Sphinx starter pack layout.

Pick a path:

- **Migrate:** the charm already executes notebooks with its own tooling, for example
  notebook workflows, `docs/_extensions` that fetch or cache notebooks, `*-with-exec`
  or `*-with-artifact` Make targets, or a `docs-latest`-style release.
- **Fresh:** no notebooks yet. Ask the user which tutorial to convert.

## 2. Wire up (both paths)

**`docs/requirements.txt`:** add
`doc-exec @ git+https://github.com/canonical/doc-exec@<tag>`. Remove `myst-nb` and
`jupyter-cache` lines; doc-exec pins compatible versions. Keep other kernel packages
the notebooks need.

**`docs/conf.py`:**

- Add `"doc_exec"` to `extensions`. Remove `"myst_nb"` if listed; doc-exec loads it,
  including the workaround needed with `canonical_sphinx`.
- Set `doc_exec_execute_workflow = "execute_tutorial_notebook.yaml"`. On a docs branch
  other than `main`, also set `doc_exec_branch`.
- Delete any `setup()` code that patches `myst_parser` or calls
  `app.setup_extension("myst_nb")`. Keep the rest of `setup()`; delete the function if
  nothing is left.
- Delete `nb_execution_mode`; doc-exec sets it per mode. Delete
  `nb_execution_timeout = 3600`, `nb_execution_raise_on_error = True`,
  `nb_execution_show_tb = True` and `nb_merge_streams = True`; doc-exec sets these.
  Keep other `nb_*` settings, and a timeout above 3600.
- `exclude_patterns` entries for `jupyter_execute` and `.jupyter_cache` can go;
  doc-exec adds them. No `.gitignore` entries are needed either; doc-exec writes a
  `.gitignore` inside both directories.

**`docs/Makefile`:**

- Remove every `-D nb_execution_mode=…`. doc-exec overrides it, so it only misleads.
- Make `SPHINX_AUTOBUILD_OPTS ?=` include
  `--ignore jupyter_execute --ignore .jupyter_cache`, or `make run` rebuilds in a loop.
  The Makefile comes from the Copier template; append the two options to the existing
  value and leave its other options, so the next template sync has a small diff.

**Workflows:** create or replace `.github/workflows/execute_tutorial_notebook.yaml` and
`.github/workflows/publish_tutorial_notebook.yaml` with the two callers from the README
quick start, pinned to `@<tag>`. Keep the charm's runner if its old workflow used a
specific one, with `with: runs-on: <runner>`. List every docs branch in the publish
`branches`.

**Read the Docs:** nothing to change. `READTHEDOCS` selects `rtd` mode.

## 3. Migrate (migrate path only)

- Delete the old notebook extensions from `docs/_extensions` and from `extensions`.
- Delete Make targets that only existed for notebooks (`html-with-exec`,
  `serve-with-exec`, `html-with-artifact`, `serve-with-artifact` and similar) and their
  help lines. `make html DOC_EXEC_MODE=execute` and `DOC_EXEC_MODE=release` replace them.
- Keep `clean-doc` removing `jupyter_execute` and `.jupyter_cache`.
- Do not delete the old release (for example `docs-latest`). List it in the pull request
  checklist for a maintainer to delete after the first publish succeeds.
- Notebooks must be committed with outputs cleared. Check with:
  `python3 -c 'import json,sys; nb=json.load(open(sys.argv[1])); print(sum(len(c.get("outputs",[])) for c in nb["cells"]))' docs/<notebook>.ipynb`
  and expect `0`.

## 4. Convert (fresh path only)

Turn the chosen tutorial into `docs/<same path>.ipynb` with a bash kernel
(`"kernelspec": {"name": "bash", "display_name": "Bash", "language": "bash"}`), and
delete the old `.md`/`.rst` file so the toctree entry resolves to the notebook.

- Prose becomes Markdown cells, unchanged.
- Each command from a `{terminal}` or console block becomes its own code cell. bash
  reports only the last command's exit status in a cell; chain with `&&` when commands
  must share a cell.
- Replace "wait until active" instructions with
  `juju wait-for application <app> --query='status=="active"' --timeout 20m`.
- Tag cells that cannot run in CI with `skip-execution` (interactive shells such as
  `multipass shell`, browser steps). They render without outputs.
- Never print secrets. For passwords the reader needs, keep the command but pipe through
  `jq` so only non-secret fields print, or tag the cell `remove-output`.
- Use a dedicated Juju model per notebook.
- Do not add `mystnb` `execution_*` metadata.

## 5. CI environment

- Setup the reader also does, such as installing concierge as the first tutorial step,
  stays in the notebook.
- Setup only CI needs, such as packing the charm, pre-pulling images or installing extra
  snaps, goes in the execute caller's `setup-command` (doc-exec v0.2.0 or later). It
  runs from the repository root before the build.
- Juju plus Kubernetes fits a standard GitHub-hosted runner. Use `runs-on` for anything
  larger.

## 6. Verify locally

From `docs/`:

```bash
make html                                  # off mode; must pass with -W
READTHEDOCS=True make html                 # rtd mode; no release yet, must still pass
git -C .. status --short                   # only intended changes
```

Run `make html DOC_EXEC_MODE=execute` only if this machine can run the tutorial
(it bootstraps Juju); otherwise rely on CI.

## 7. Verify in CI

1. Push a branch and open a draft pull request. The `execute` job of the execute
   caller must pass.
2. Download the artifact and check that each notebook has outputs:
   `gh run download <run-id> --name executed-notebooks --dir /tmp/nb`.
3. After merge, check `gh release view doc-exec-main` lists
   `executed-notebooks.zip` and `commit.txt`, and that `commit.txt` is the merge commit.
4. In a fresh clone, `make html DOC_EXEC_MODE=release` renders the outputs.

## 8. Hand off

Open the pull request as a draft. Its description lists:

- [ ] Execute caller passed; artifact checked.
- [ ] `requirements.txt` and both workflow `uses:` lines pin the same doc-exec tag.
- [ ] Spelling and Vale pass (they check notebook prose too).
- [ ] After the first publish: delete the old release `<name>` (migrate path).

## Gotchas

- Sphinx runs with `-W`; a notebook warning fails the build.
- The PDF build needs the Mermaid CLI (`mmdc`) when the docs use Mermaid; that failure
  is not doc-exec's.
- A notebook committed with outputs fails the execute workflow.
- Merge only after the execute run finishes; publish waits for it up to
  `wait-timeout` seconds.
- `.readthedocs.yaml` may cancel pull request builds with no `docs/` changes (exit
  183). That is expected.
