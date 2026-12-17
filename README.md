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
- Resize filesystem and partition together, with a safety-buffer
  slider (used space + 15%); offline filesystems unmount, check,
  resize, and mount again in one flow
- Move partitions with a GParted-style disk map: see where the
  partition sits, drag left or right into free space, ghost shows
  where it lands
- Format with a visual filesystem picker (ext4, btrfs, xfs,
  exfat, vfat, ntfs) and a final confirm dialog naming the
  exact device, size, filesystem, and label
- Create partitions in free space — size slider, filesystem
  cards, label — created, formatted, and mounted in one flow
- Delete partitions with a confirm dialog naming the exact
  device; mounted partitions unmount first in the same flow,
  system volumes refuse in plain words
- Actions overlay per drive or partition (top bar, Alt+A, or
  right-click the row); Benchmark is a universal top-bar button
- SMART health at a glance, °C/°F toggle that persists
- Read-only benchmark with pause, resume, and cancel
- Auto-refresh when drives appear or vanish
- Keybinds overlay (Alt+K), details toggle (Alt+D),
  operations toggle (Alt+O)
- `omadisk --test` runs the suite and opens an
  Omarchy-themed HTML report

What's coming:

- Operation chains: queue steps, run in order, stop on failure
- A wizard: "I want a games drive" plots partition, format,
  label, mount point, and fstab, showing every step first
- A bar companion widget for drive health at a glance

## Design

- Python + PySide6 (Qt), class-based and modular:
  one focused module per job (drives, mounts, crypto,
  benchmark, labels, eject, watcher, theme, runner, topbar)
- Guards decide, executors act, the UI explains —
  every refusal is a sentence a person can act on
- Reads `~/.local/state/omarchy/current/theme/colors.toml`;
  falls back to a built-in palette without Omarchy
- Styles live in style files: `style.qss` for the app,
  `style.css` for the test report
- Confirm-before-destroy, always with the exact device named
- No silent operations; plain-language errors;
  every action announces itself

## Command line

GUI and CLI both — same guards, same plain words. No verb opens
the app; a verb runs in the terminal, fdisk-style:

```bash
omadisk list                 # alias: ls
omadisk show Games
omadisk mount sdc1
omadisk eject sdc
omadisk smart sda            # alias: health
omadisk benchmark sda1       # alias: bench
omadisk rename sdc1 Test
omadisk resize sdc1 0.2
omadisk create partition usb 50gb Games
omadisk format sdc1 ext4 --label Test   # alias: mkfs
omadisk move sdc1 100
omadisk delete sdc2          # alias: rm
```

Devices answer to name (`sdc1`), path (`/dev/sdc1`), or label
(`Games`); `usb` means the one removable drive plugged in.
Destructive verbs ask first unless `--yes` is given. Aliases:
`ls`, `info`, `umount`, `label`, `health`, `bench`, `mkfs`,
`new`, `rm`.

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