**omadisk 0.1.0 — first public release**

Omarchy shouldn't need GNOME to manage a disk.

**What's here**
- Drive/partition tree with friendly names, SMART health, Omarchy theme support
- Mount, unmount, eject, rename labels — plain-words refusals
- Resize with safety-buffer slider, drag-to-move partitions, format picker, create, delete
- Change mount point with fstab following; universal mount name check; stale fstab sweep
- Job queue with reorder/remove, Apply button, one password for the whole run
- Wizard recipes plotted step by step, live step reporting
- Full CLI beside the GUI

**Known limits**
- LUKS lock/unlock built, proof against a real locked volume lands in 0.1.5
- NTFS resize not wired yet, lands with LUKS
- No desktop entry yet — packaging patch is 0.1.1

**Install**

    git clone https://github.com/elenanight/omadisk
    cd omadisk && ./install.sh
