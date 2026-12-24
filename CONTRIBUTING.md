# Contributing

Thanks for looking at omadisk.

## Ground rules

- Work on a branch, never directly on `main`.
- Flow: branch -> `dev` -> test -> `main`.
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

Say what changed, why, and how you tested it. Keep one change
per pull request.
