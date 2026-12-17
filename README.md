# omadisk

A disk manager for Omarchy — between GNOME Disks and GParted,
with pausable, chainable operations.

Omarchy shouldn't need GNOME to manage a disk. omadisk is a
native-feeling desktop app that reads your current Omarchy theme,
shows your drives and partitions honestly, and queues disk
operations as a chain you can pause, resume, and stop cleanly.

## Status

Early, but real. What works today:

- Drive and partition tree, nested volumes included
  (LUKS containers show their unlocked filesystem inside)
- Omarchy theme support — follows your active theme automatically,
  scrollbars and dialogs included
- Mount / unmount with plain-words refusals
  (system volumes and fstab mounts explain themselves)
- LUKS unlock / lock; passphrases go straight to udisks2,
  never stored, logged, or placed on a command line
- Eject removable drives; internal drives get no eject action
- Rename filesystem labels, with per-filesystem length limits
- SMART health at a glance, °C/°F toggle that persists
- Read-only benchmark with pause, resume, and cancel
- Auto-refresh when drives appear or vanish
- Keybinds overlay (Alt+K), details toggle (Alt+D),
  operations toggle (Alt+O)
- `omadisk --test` runs the suite and opens an
  Omarchy-themed HTML report

What's coming:

- Resize with a safety-buffer slider, then move, then format —
  in that order, guardrails first
- Operation chains: queue steps, run in order, stop on failure
- A wizard: "I want a games drive" plots partition, format,
  label, mount point, and fstab, showing every step first
- A bar companion widget for drive health at a glance

## Design

- Python + PySide6 (Qt), class-based and modular:
  one focused module per job (drives, mounts, crypto,
  benchmark, labels, eject, watcher, theme)
- Guards decide, executors act, the UI explains —
  every refusal is a sentence a person can act on
- Reads `~/.local/state/omarchy/current/theme/colors.toml`;
  falls back to a built-in palette without Omarchy
- Styles live in style files: `style.qss` for the app,
  `style.css` for the test report
- Confirm-before-destroy, always with the exact device named
- No silent operations; plain-language errors;
  every action announces itself

## Running it

Requires Python 3.14+, [uv](https://docs.astral.sh/uv/), and udisks2
(present on Omarchy). A polkit authentication agent must be running
for actions that need administrator approval, such as ejecting a
drive — Omarchy's shell provides one.

```bash
uv sync
uv run omadisk
```

Requires a Nerd Font for drive icons (Omarchy includes one).
Without it the app still runs; icons may show as boxes.

## Developing

```bash
uv run ruff format .
uv run ruff check .
uv run omadisk --test
```

The test command runs the pytest suite and opens an
Omarchy-themed HTML report in your browser. Guards are tested
first, before any executor exists — destructive operations
earn their code.

## License

MIT