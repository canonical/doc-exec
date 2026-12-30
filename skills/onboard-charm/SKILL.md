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

Use the highest `vX.Y.Z` tag from
`git ls-remote --tags --refs https://github.com/canonical/doc-exec 'v*'` as `<tag>`
everywhere. doc-exec versions are Git tags, not releases; never pin a `doc-exec-*`
tag, which is a moving outputs release.

## 1. Assess

From the charm repository root:

```bash
ls docs/Makefile docs/conf.py docs/requirements.txt .readthedocs.yaml
find docs -name '*.ipynb' -not -path '*/.venv/*' -not -path '*/jupyter_execute/*' -not -path '*/.jupyter_cache/*'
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

Agree on the end result before editing: which tutorial becomes a notebook, which
steps CI will execute, and whether it deploys published charms or builds the PR's
charm. These are different tests. Prefer the tutorial's published Charmhub channels
when the goal is to test the reader's instructions, as in WordPress PR #409. A PR
build needs extra setup and must not silently change what readers are told to deploy.
Check repository instructions and existing work before creating branches or PRs.

## 2. Wire up (both paths)

**`docs/requirements.txt`:** add
`doc-exec @ git+https://github.com/canonical/doc-exec@<tag>`. Remove `myst-nb` and
`jupyter-cache` lines; doc-exec pins compatible versions. Keep other kernel packages
the notebooks need.

**`docs/conf.py`:**

- Add `"doc_exec"` to `extensions`. Remove `"myst_nb"` if listed; doc-exec loads it,
  including the workaround needed with `canonical_sphinx`.
- Keep an explicitly listed `myst_parser` unless the project's configuration requires
  otherwise. Verify the actual docs build with its theme and extension order.
- Set `doc_exec_repo` to the canonical `owner/repository` so fork checkouts also
  fetch the intended outputs.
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
  `.gitignore` inside both directories. Leave existing entries.

**`docs/Makefile`:**

- Remove every `-D nb_execution_mode=…`. doc-exec overrides it, so it only misleads.
- Make `SPHINX_AUTOBUILD_OPTS ?=` include
  `--ignore jupyter_execute --ignore .jupyter_cache`, or `make run` rebuilds in a loop.
  The Makefile comes from the Copier template; append the two options to the existing
  value and leave its other options, so the next template sync has a small diff.

**Workflows:** create or replace `.github/workflows/execute_tutorial_notebook.yaml` and
`.github/workflows/publish_tutorial_notebook.yaml` with the two callers from the README
quick start, pinned to `@<tag>`. If the old execute workflow used a specific runner,
pass it to the execute caller with `with: runs-on: <runner>`; publish has no such
input. List every docs branch in the publish
`branches`. Delete any other notebook execute or publish workflow found in step 1, or
remove its notebook jobs if it also runs unrelated ones. If you keep a different
execute filename, set `doc_exec_execute_workflow` and the publish caller's
`execute-workflow-file` to it.

**Read the Docs:** nothing to change. `READTHEDOCS` selects `rtd` mode.

**Check the notebooks:** for every notebook, existing or newly written:

- Committed with outputs cleared. Check with:
  `python3 -c 'import json,sys; nb=json.load(open(sys.argv[1])); print(sum(len(c.get("outputs",[])) for c in nb["cells"]))' docs/<notebook>.ipynb`
  and expect `0`.
- No notebook-level `metadata.mystnb.execution_*` keys. The execute build rejects them;
  remove any that exist and never add them.
- No real credentials, tokens or hostnames. Read the existing notebooks for them. A
  notebook must never use real credentials or reach real infrastructure. CI publishes
  executed outputs as-is in a public release, and `remove-output` only hides rendering.
  Credentials generated by the throwaway CI deployment, for example an initial admin
  password, must be assessed before publishing: the artifact and release are public
  even when the output is hidden on the rendered page. Prefer not to print credentials.

**Version updates:** keep the requirements pin and both workflow refs in step. Check
Renovate's rules: if it updates only the workflow refs, configure coordinated updates
or disable those updates and document that all three pins must be bumped together.

## 3. Migrate (migrate path only)

- Delete the old notebook extensions from `docs/_extensions` and from `extensions`,
  the `sys.path` insert for that directory if nothing else uses it, imports left unused,
  and unit tests that import the removed modules (`git grep <module> -- tests`).
- Delete Make targets that only existed for notebooks (`html-with-exec`,
  `serve-with-exec`, `html-with-artifact`, `serve-with-artifact` and similar) and their
  help lines. `make html DOC_EXEC_MODE=execute` and `DOC_EXEC_MODE=release` replace them.
  Update docs that name the removed targets (`git grep 'with-exec\|with-artifact'`),
  and add a changelog entry if the repository keeps one.
- Keep `clean-doc` removing `jupyter_execute` and `.jupyter_cache`.
- Do not delete the old release (for example `docs-latest`). List it in the pull request
  checklist for a maintainer to delete after the first publish succeeds.

## 4. Convert (fresh path only)

Turn the chosen tutorial into `docs/<same path>.ipynb` with a bash kernel
(`"kernelspec": {"name": "bash", "display_name": "Bash", "language": "bash"}`), and
delete the old `.md`/`.rst` file so the toctree entry resolves to the notebook.

- Preserve prose and intent, page paths, labels, links, metadata and toctree entries.
  Translate reStructuredText roles and directives to valid MyST; check rendered pages
  and cross-references rather than assuming the source conversion preserved them.
  In particular, `:::` directives require MyST's `colon_fence` extension; otherwise
  they can silently render as literal text. Use backtick-fenced directives when that
  extension is not enabled, with a longer outer fence around nested code blocks, and
  verify that admonitions actually render as boxes.
- Check the rendered theme's edit and view-source links. For Ulwazi versions that use
  `default_source_extension`, set `page_source_suffix` to `.ipynb` in an
  `html-page-context` handler for notebook pages; do not change the default for every
  page in a mixed-format documentation set.
- Each command from a `{terminal}` or console block becomes its own code cell. bash
  reports only the last command's exit status in a cell; chain with `&&` when commands
  must share a cell.
- Replace "wait until active" instructions with
  `juju wait-for application <app> --query='status=="active"' --timeout 20m`.
  Wait only after all required relations and configuration are in place, and do not
  wait for an application to become active when it is expected to be blocked.
- Tag optional, conditional, interactive or destructive commands that must not run in
  CI with `skip-execution` (for example `multipass shell`, fallback bootstrap and
  deleting a reader's VM). They render without outputs. Do not skip validation merely
  because it is inconvenient; automate a safe check when possible.
- Replace example IP addresses with values discovered from the current deployment.
  Fail on unsuccessful checks, including absent or null values (for example, use
  `jq -e`), and enable `pipefail` when an earlier pipeline command must succeed.
  Add an HTTP or other workload-specific check where it can be run safely, rather than
  assuming that an active Juju status proves the service works.
- Use a dedicated Juju model per notebook.

## 5. CI environment

- Setup the reader also does, such as installing concierge as the first tutorial step,
  stays in the notebook.
- Setup only CI needs, such as packing the charm, pre-pulling images or installing extra
  snaps, goes in the execute caller's `setup-command` (doc-exec v0.2.0 or later). It
  runs from the repository root before the build.
- Check runner architecture, resources, privileges and networking against the tutorial;
  do not assume a standard GitHub-hosted runner can run every Juju/Kubernetes setup.
- For recurring cluster networking failures, collect safe diagnostics on failure,
  such as routes and Kubernetes DNS pod, service and endpoint status. Preserve the
  original build failure exit status and avoid logging credentials. A DNS connection
  error does not by itself identify whether the cause is cluster readiness, network
  configuration or an external service.

## 6. Verify locally

From `docs/`, after `make clean` so the venv picks up the new `requirements.txt`:

```bash
make html                                  # off mode; must pass with -W
READTHEDOCS=True READTHEDOCS_VERSION_TYPE=branch READTHEDOCS_GIT_IDENTIFIER=main \
  make html                                # rtd mode; no release yet, must still pass
git -C .. status --short                   # only intended changes
```

canonical-sphinx needs the two extra `READTHEDOCS_*` variables. If a check fails for a
reason doc-exec did not cause, confirm it fails on the default branch too and report
it in the pull request instead of fixing it here. If the theme needs Git history,
check whether a shallow checkout caused the failure before changing the docs.
Validate the notebook with `nbformat` and run doc-exec's source preflight from the
installed version; these checks do not replace a rendered-page or execution review.

Run `make html DOC_EXEC_MODE=execute` only if this machine can run the tutorial
(it bootstraps Juju); otherwise rely on CI.

## 7. Verify in CI

1. Follow repository instructions for committing and pushing; if allowed, open a
   draft pull request. The `execute` job of the execute caller must pass. Inspect the
   other PR checks too, including documentation spelling, link and release-note checks;
   a passing notebook run does not imply that the whole PR is ready.
2. Download the artifact from the run for the current PR commit:
   `gh run download <run-id> --name executed-notebooks --dir /tmp/opencode/nb`.
   Confirm expected code cells ran and deliberately skipped cells did not. Inspect the
   actual outputs for errors, correctness and sensitive data before publication; a
   successful job and the presence of outputs alone are not sufficient.
   Build an artifact-mode preview and compare the rendered outputs with the artifact:
   look for repeated stream output, noisy retries that resemble failures, and status
   output that contradicts the surrounding prose. Check that any new command-line
   dependencies are documented for readers, not just installed on the CI runner.
3. After merge, check `gh release view doc-exec-<branch>` (the docs branch with `/`
   replaced by `-`) lists `executed-notebooks.zip` and `commit.txt`, and that
   `commit.txt` is the merge commit.
4. In a fresh clone, `make html DOC_EXEC_MODE=release` renders the outputs.

## 8. Hand off

Open the pull request as a draft if repository instructions permit; otherwise hand off
the local changes and any remaining validation to a human. Its description lists:

- [ ] Execute caller passed; artifact checked.
- [ ] `requirements.txt` and both workflow `uses:` lines pin the same doc-exec tag.
- [ ] Spelling and Vale pass. Check whether the docs lint targets cover `.ipynb`; if
      they do not, say so in the description.
- [ ] After the first publish: delete the old release `<name>` (migrate path).

## Gotchas

- Sphinx runs with `-W`; a notebook warning fails the build.
- Docs lint targets (`vale`, `spelling`) often glob only `*.{md,rst}`, so notebook prose
  goes unchecked. Look at the Makefile globs and note any gap in the PR description.
- The PDF build needs the Mermaid CLI (`mmdc`) when the docs use Mermaid; that failure
  is not doc-exec's.
- A notebook committed with outputs fails the execute workflow.
- Merge only after the execute run finishes; publish waits for it up to
  `wait-timeout` seconds.
- Scheduled and manually dispatched executions detect failures but do not themselves
  refresh the branch release; publish takes outputs from a qualifying merged PR.
- Publish fails if the merge changed a notebook, which happens when the pull request was
  behind a notebook change. Update the branch before merging.
- `.readthedocs.yaml` may cancel pull request builds with no `docs/` changes (exit
  183). That is expected.
