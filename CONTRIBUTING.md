# Contributing

## Set up

```console
$ uv sync
```

## Test

```console
$ uv run pytest            # unit and integration tests
$ uv run pytest -m slow    # builds a fresh venv and installs doc-exec from this checkout
```

`tests/conftest.py` sets `no_proxy` for the local HTTP test servers. CI runs the suite
on Sphinx 7.4 and 8 (see `.github/workflows/test.yaml`).

## Check

```console
$ uv run ruff check
$ uv run ruff format <files you changed>
$ uvx --from actionlint-py actionlint
```

## Prove workflow changes

Unit tests do not cover the reusable workflows. The dogfood workflows run them on
`example/docs`:

- `Dogfood execute` runs on every pull request. Check that it passes and that its
  `executed-notebooks` artifact holds `tutorial.ipynb` at the root.
- After merge, `Dogfood publish` replaces the `doc-exec-main` release, and its
  `verify` job builds the example in `release` mode.
- To test the failure alert, push a branch whose notebook raises, then run
  `gh workflow run dogfood-execute.yaml --ref <branch>` twice. The first run opens an
  issue; the second comments on it.

## Release

1. Set `version` in `pyproject.toml`, and update the `@vX.Y.Z` pins in `README.md`.
2. Merge, then tag the merge commit: `git tag -s vX.Y.Z -m "doc-exec vX.Y.Z"` and
   `git push origin vX.Y.Z`.

Charms pin the same tag in `docs/requirements.txt` and in both workflow `uses:` lines.

## Onboarding skill

`skills/onboard-charm/SKILL.md` tells an agent how to onboard a charm. Update it in the
same pull request as any change to workflow inputs, configuration values, modes or the
release layout that it describes.
