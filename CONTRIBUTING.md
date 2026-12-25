# Contributing

Thanks for looking at omadisk.

## Branches and releases

Two long-lived branches, with different jobs:

- `main` is released code only. It always matches the latest
  published release tag. Nobody pulling `main` gets unreleased
  code.
- `dev` is the next release in progress. It is always one step
  ahead of `main` and may carry unfinished work. Installing
  from `dev` is at your own risk.

The flow:

1. Work on a short-lived feature or fix branch, never directly
   on `main`. Pull requests target `dev`.
2. Merge to `dev` and test. The suite must be all green on
   `dev` before a release is drafted.
3. The version bump lands on `dev` as part of release prep:
   `uv run python scripts/bump_version.py patch` (or `minor`,
   `major`, or an explicit `X.Y.Z`). It rewrites the single
   version source in `pyproject.toml`, re-locks `uv.lock` to
   match, and refuses to run on `main` or a dirty tree.
4. The release is cut and drafted from `dev`, then published by
   the maintainer. Only the maintainer publishes releases.
5. Only after publishing does `main` update: `dev` merges to
   `main` and both branches are pushed, back in sync until the
   next round of work puts `dev` ahead again.

Hotfixes branch from `main`, ship as a patch release, and merge
back to `dev` so the fix is never lost.

## Ground rules

- Conventional Commits messages.
- New Python code is class-based and modular by cohesion.
- Guards decide, executors act, the UI explains. Every refusal
  is a sentence a person can act on.
- Destructive operations earn their code: tests first.

## Developing

    uv sync
    uv run omadisk
    uv run ruff check .
    QT_QPA_PLATFORM=offscreen uv run pytest -q

## Pull requests

Target `dev`. Say what changed, why, and how you tested it.
Keep one change per pull request.
