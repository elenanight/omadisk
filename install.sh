#!/usr/bin/env bash
# Install omadisk as a plain command + desktop entry.
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v uv >/dev/null 2>&1; then
    echo "omadisk needs uv: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi
uv tool install --force .
mkdir -p ~/.local/share/applications ~/.local/share/icons/hicolor/scalable/apps
cp packaging/omadisk.desktop ~/.local/share/applications/
cp packaging/omadisk.svg ~/.local/share/icons/hicolor/scalable/apps/
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database ~/.local/share/applications || true
echo "Installed. Try: omadisk list"
if [ "${1:-}" = "--polkit" ]; then
    sudo install -Dm644 packaging/org.omadisk.policy /usr/share/polkit-1/actions/org.omadisk.policy
    sudo install -Dm755 packaging/omadisk-helper /usr/lib/omadisk/omadisk-helper
    sudo mkdir -p /usr/lib/omadisk/omadisk
    sudo cp src/omadisk/*.py src/omadisk/*.qss src/omadisk/*.css /usr/lib/omadisk/omadisk/
    echo "Polkit policy + helper installed (one kept authorization)."
fi
