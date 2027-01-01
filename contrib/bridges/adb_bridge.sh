#!/usr/bin/env bash
# 1-Command Single-Device Android / Redroid ADB Bridge Launcher (Linux / macOS)
# Usage:
#   bash contrib/bridges/adb_bridge.sh                    # interactive device picker (127.0.0.1:8927)
#   bash contrib/bridges/adb_bridge.sh --host 0.0.0.0 --serial <SERIAL>
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$SCRIPT_DIR/adb_bridge.py" "$@"
