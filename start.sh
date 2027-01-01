#!/usr/bin/env bash
# DarkBox Foundry v0.4.5 — 1-Command Launcher (Linux / macOS)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

if command -v foundry >/dev/null 2>&1; then
  exec foundry up "$@"
fi

for py in python3.13 python3.12 python3.11 python3; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    exec "$py" -m darkbox_foundry.cli up "$@"
  fi
done

echo "ERROR: Python >= 3.11 not found. Run ./install.sh first." >&2
exit 1
