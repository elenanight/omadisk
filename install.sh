#!/usr/bin/env bash
# Install omadisk as a plain command: omadisk list
set -euo pipefail
cd "."
if ! command -v uv >/dev/null 2>&1; then
    echo "omadisk needs uv: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
fi
uv tool install --force .
echo "Installed. Try: omadisk list"
