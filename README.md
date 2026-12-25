# omadisk

<p align="center"><img src="packaging/omadisk.svg" width="128" alt="omadisk icon"></p>

[![release](https://img.shields.io/github/v/release/elenanight/omadisk?label=release&color=orange)](https://github.com/elenanight/omadisk/releases)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![python](https://img.shields.io/badge/python-3.14%2B-7c3aed?logo=python&logoColor=ffd43b)](https://www.python.org)
[![Omarchy](https://img.shields.io/badge/platform-Omarchy-9ece6a?labelColor=1a1b26&logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyBmaWxsPSJub25lIiBoZWlnaHQ9IjEyMDAiIHZpZXdCb3g9IjAgMCAxMjAwIDEyMDAiIHdpZHRoPSIxMjAwIiB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPjxwYXRoIGNsaXAtcnVsZT0iZXZlbm9kZCIgZD0ibTEyMDAgMTIwMGgtNDgwdi04MGg0MDB2LTEwNDBoLTQ3OS45OTZ2MTYwaC00MDB2NzIwaDcyMHYtNzIwaC04MHYtODBoMTU5Ljk5NnY4ODBoLTQwMHYxNjBoLTY0MHYtMTIwMGgxMjAwem0tMTEyMC04MGg0ODB2LTgwaC00MDBsLjAwNC00MDBoLTgwLjAwNHptMC01NjBoODAuMDA0di00MDBoNDAwdi04MGgtNDgwLjAwNHoiIGZpbGw9IiM5ZWNlNmEiIGZpbGwtcnVsZT0iZXZlbm9kZCIvPjwvc3ZnPg%3D%3D)](https://omarchy.org) [![Arch Linux](https://img.shields.io/badge/platform-Arch%20Linux-1793D1?logo=arch-linux&logoColor=white)](https://archlinux.org)
[![tests](https://github.com/elenanight/omadisk/actions/workflows/tests.yml/badge.svg)](https://github.com/elenanight/omadisk/actions/workflows/tests.yml)

Omarchy-native disk manager — wizard-built drives, plotted operation chains, plain-words guardrails, pausable and chainable.

Omarchy shouldn't need GNOME to manage a disk. omadisk is a
native-feeling desktop app that reads your current Omarchy theme,
shows your drives and partitions honestly, and queues disk
operations as a chain you can pause, resume, and stop cleanly.

![omadisk main window](docs/screenshot.png)

## Status

Early, but real. Latest release: **0.1.4** (shipped) — a
helper safety pass: a stale installed helper is detected and
offered as an update, partition delete refuses system mounts,
and resize trusts the e2fsck exit code — plus release notes in
an in-app overlay and an upgrade restart countdown, on top of
the SMART detail view and benchmark history from 0.1.3 and
the update check with one-click upgrade. On dev for 0.1.5:
LUKS lock/unlock proven on a real volume, and NTFS resize —
the groundwork Keeper's sealed vault will stand on.
What works today:

### See your disks

- Drive and partition tree, nested volumes included
  (LUKS containers show their unlocked filesystem inside)
- Friendly drive names — Seagate HDD, USB drive, 512GB SSD —
  with the full model kept in the details pane
- SMART health at a glance, °C/°F toggle that persists; the
  Passing / Warning / Failing status is a button that opens the
  SMART detail view: every attribute in plain words, verdict first
  (SATA and NVMe, through udisks2)
- Auto-refresh when drives appear or vanish; newly plugged
  removable partitions mount themselves while the app is open
- Omarchy theme support — follows your active theme automatically,
  scrollbars and dialogs included

### Do one thing safely

- Mount / unmount with plain-words refusals
  (system volumes and fstab mounts explain themselves)
- LUKS unlock / lock; passphrases go straight to udisks2,
  never stored, logged, or placed on a command line
- Eject removable drives, unmounting first in the same flow;
  internal drives get no eject action
- Rename filesystem labels, with per-filesystem length limits
- Resize filesystem and partition together, with a safety-buffer
  slider (used space + 15%); offline filesystems unmount, check,
  resize, and mount again in one flow — and the check is judged
  by the fsck exit code, never by words in its output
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
  system volumes refuse in plain words — and the privileged
  helper checks again on its own side, so no path reaches the
  delete for a system mount
- Change a mount point: rename where a partition mounts, its
  fstab entry updates to match (with backup), and it remounts
  there — rolling back if anything fails
- One universal mount name check everywhere a mount point is
  named — wizard, actions, helper: a name already used in
  fstab or live-mounted by another drive is refused by name
- Benchmark button opens an overlay: pick a path, run the
  read-only test (pause, resume, cancel), and see benchmark
  history with a trend line in the same place; a partition's
  details show its last result (device and label only in
  history — never serials or UUIDs)

<table>
  <tr>
    <td align="center"><img src="docs/actions.png" width="360" alt="Actions overlay"><br><sub>Actions overlay</sub></td>
    <td align="center"><img src="docs/menu.png" width="360" alt="Top-bar menu"><br><sub>Top-bar menu — updates, release notes, helper</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/wizard_1.png" width="360" alt="Wizard recipes"><br><sub>Wizard — pick a recipe</sub></td>
    <td align="center"><img src="docs/wizard_2.png" width="360" alt="Wizard drive choice"><br><sub>Wizard — choose a drive</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/wizard_3.png" width="360" alt="Wizard details"><br><sub>Wizard — the details</sub></td>
    <td align="center"><img src="docs/smart.png" width="360" alt="SMART detail view"><br><sub>SMART detail — verdict first, every attribute in plain words</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img src="docs/benchmark.png" width="360" alt="Benchmark overlay"><br><sub>Benchmark — read-only test, history with trend</sub></td>
  </tr>
</table>

### Flow

- Actions overlay per drive or partition (top bar, Alt+A,
  Enter, Menu key, or right-click the row), two-column glyph
  menu with FSTAB / ENCRYPTED / USB chips, full keyboard
  tab order with accent focus; Benchmark is a universal
  top-bar button
- Operations strip with a live elapsed timer on every job —
  pause stops the clock — and a plain "Took 0:07" at the end
- Job queue: stack actions from anywhere, reorder or remove
  waiting jobs, then hit **Apply** — one password authorizes
  the whole run through a privileged helper session; stale
  fstab entries are swept automatically at the start
- Keybinds overlay (Alt+K), details toggle (Alt+D),
  operations toggle (Alt+O)
- Wizard (Alt+W) over operation chains: recipes plotted step
  by step before anything runs — including unmounting the
  drive first and mounting existing partitions back after —
  executed in order with each step reporting live, stopping
  cleanly on failure, pause and cancel between steps, one
  password for the whole plot. Recipes: games/dev/projects
  drive (partition, format, label, mount point, fstab with
  backup) and virtual test disk (qcow2)
- Full CLI beside the GUI: list, show, mount, eject, smart,
  benchmark, rename, resize, create, format, move, delete —
  with aliases and sentence-style create
- `omadisk --test` runs the suite and opens an
  Omarchy-themed HTML report
- Update check on startup against GitHub releases: a banner
  announces each new version once, with release notes and a
  one-click Upgrade button (uv-tool installs reinstall from the
  release tag; a clean git checkout fast-forwards and syncs).
  Release notes also live in an in-app overlay in the top-bar
  menu, and a finished upgrade offers Restart now or Later,
  with a 3-2-1 countdown before it relaunches itself.
  `omadisk update --check` does the same look from the terminal.
  Offline, it stays silent; nothing upgrades without your click
- First run offers to install the polkit policy and privileged
  helper (one administrator approval), so queued operations take
  one password for the whole run; declining is remembered and the
  top-bar menu can install it later. If the installed helper
  falls behind the app, the same offer returns as an Update

Known limits today:

- LUKS lock/unlock is built but not yet proven against a real
  locked volume — that proof is the 0.1.5 build
- NTFS resize is not wired up yet; it lands with LUKS
- The polkit policy/helper installs on first run if you approve
  it (or later from the top-bar menu, or `./install.sh --polkit`),
  and an out-of-date installed helper is offered as an update
  the same way; without it, authorization falls back to one
  prompt per queue run

What's coming:

- NTFS/vfat/exfat shrink with the filesystem tool first,
  then the partition
- More wizard recipes:
  - "Copy this partition / clone this drive" — GParted-style
    copy-paste with progress, verify, and eject in the chain
  - "Make an ISO from this disk" and "Mount this ISO like a
    drive" — image out, image in, the way Windows had it
  - "Build me a Keeper" — a named vault for ISOs, virtual
    disks, and VM images
- Keeper (coming soon): the fourth top-bar category, after
  the wizard — the vault is a qcow2 file that grows as you
  use it, snapshots, travels as one file, and can be
  LUKS-sealed; Keeper mounts images like drives and ejects
  them back to the shelf. Actions, Wizard, Benchmark, Keeper.
- Later, separately: a bar companion QML plugin for drive
  health at a glance — a thin face over the CLI, not packaged
  with the app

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

## Command line 🆕

**New:** GUI and CLI both — same guards, same plain words.
Unlike GNOME Disks, you never choose between clicking and
scripting. No verb opens the app; a verb runs in the terminal,
fdisk-style:

```bash
omadisk                      # open the GUI
omadisk list                 # list drives (alias: ls)
omadisk show Games           # one device in detail (alias: info)
omadisk mount sdc1
omadisk unmount sdc1         # alias: umount
omadisk eject sdc            # unmounts first, then powers off
omadisk smart sda            # health, temperature (alias: health)
omadisk smart sda --detail   # every SMART attribute, verdict first
omadisk benchmark sda1       # read-only speed test (alias: bench)
omadisk benchmark history    # recorded runs and trend
omadisk benchmark --history  # same, alias form
omadisk rename sdc1 Test     # alias: label
omadisk resize sdc1 0.2      # new size in GiB
omadisk create partition usb 50gb Games
omadisk format sdc1 ext4 --label Test   # alias: mkfs
omadisk move sdc1 100        # shift right 100 MiB; negative is left
omadisk delete sdc2          # alias: rm
omadisk mountpoint sda1 /mnt/games   # rename mount point, fstab follows
omadisk release sda1         # release from fstab and unmount
omadisk cleanup              # sweep stale fstab entries
omadisk update               # check GitHub releases, upgrade if newer
omadisk --test               # run the suite, open the report
```

How to read the commands:

- **Devices answer to anything** — name (`sdc1`), path
  (`/dev/sdc1`), or label (`Games`). `usb` means the one
  removable drive plugged in; if more than one is, name it.
- **Create reads like a sentence** —
  `omadisk create partition usb 50gb Games` finds free space,
  creates, formats (ext4 unless you name a filesystem), labels,
  and mounts in one flow. Sizes take `mb`, `gb`, or `tb`.
- **Destructive verbs ask first** — resize, format, create,
  move, and delete name the exact device and wait for `yes`,
  unless `--yes` is given for scripts.
- **Refusals are sentences** — the same plain words as the GUI.
  System volumes and fstab mounts explain themselves instead of
  failing cryptically.
- **Aliases** — `ls`, `info`, `umount`, `label`, `health`,
  `bench`, `mkfs`, `new`, `rm`.
- One entry point in `pyproject.toml` serves all three faces:
  GUI, CLI, and `--test`.

## Running it

Requires Python 3.14+, [uv](https://docs.astral.sh/uv/), and udisks2
(present on Omarchy). A polkit authentication agent must be running
for actions that need administrator approval, such as ejecting a
drive — Omarchy's shell provides one.

```bash
uv sync
uv run omadisk
```

To get `omadisk` as a plain command from anywhere, install it
as a uv tool once:

```bash
./install.sh
omadisk list
```

After that, staying current is one command — `omadisk update`
checks GitHub releases and upgrades in place (`--check` only
reports). The GUI does the same look on startup and offers the
upgrade in a banner. After pulling new code from a checkout,
refresh the installed copy with `uv tool install --force .`

Requires a Nerd Font for drive icons (Omarchy includes one).
Without it the app still runs; icons may show as boxes.

Branch note: `main` always matches the latest published
release. `dev` is the next release in progress, one step ahead;
installing from `dev` is at your own risk. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the branch and release
rules.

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

## Roadmap to AUR

| Version | What lands |
|---|---|
| 0.1.2 | Update check + one-click upgrade, polkit helper first-run install — shipped |
| 0.1.3 | SMART detail view, benchmark history — shipped |
| 0.1.4 | Helper safety pass: stale-helper update detection, partition-delete guard for system mounts, e2fsck exit-code verdict for resize; in-app release notes overlay, upgrade restart countdown — shipped |
| 0.1.5 | LUKS lock/unlock proven on a real volume, NTFS resize — next up |
| 0.1.6 | Keeper groundwork (qcow2 vault shelf) |
| 0.1.7 | Clone/copy and ISO wizard recipes |
| 0.1.8 | Visual fstab panel from the hamburger menu: read-only entry cards with attribute chips (filesystem type, mount options, nofail, pass number), stale-entry warning chips |
| 0.1.9 | Bar companion plugin |
| 0.1.10 | i18n groundwork |
| 0.1.11 | Accessibility pass |
| 0.2.0 | AUR package |

## License

MIT