# omadisk

A disk manager for Omarchy — between GNOME Disks and GParted,
with pausable, chainable operations.

Omarchy shouldn't need GNOME to manage a disk. omadisk is a
native-feeling desktop app that reads your current Omarchy theme,
shows your drives and partitions honestly, and queues disk
operations as a chain you can pause, resume, and stop cleanly.

## Status

Early. What works today:

- Drive and partition tree (model, size, filesystem, mount point)
- Filesystem free space and used percentage
- Omarchy theme support — follows your active theme automatically

What's coming:

- Mount / unmount / unlock via udisks2
- SMART health at a glance
- Format, image, and benchmark as jobs with progress
- Operation chains: queue steps, run in order, stop on failure
- A bar companion widget for drive health at a glance

## Running it

Requires Python 3.14+ and uv.

    uv run omadisk

Requires a Nerd Font for drive icons (Omarchy includes one).
- Without it the app still runs; icons may show as boxes.

## Design

- Python + PySide6 (Qt), class-based and modular
- Reads `~/.local/state/omarchy/current/theme/colors.toml`;
  falls back to a built-in palette without Omarchy
- Confirm-before-destroy, always with the exact device named
- No silent operations; plain-language errors

## License

MIT