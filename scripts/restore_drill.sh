#!/usr/bin/env bash
# Restore drill for the local backends: back up the current data directory, restore it
# into an empty temporary directory and verify every ledger chain there.
# The live data directory is only read. See docs/07-runbooks/backup-restore.md.
set -euo pipefail

KAIROS="${KAIROS:-.venv/bin/kairos}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

started=$(date +%s)
"$KAIROS" backup --out "$work/backup"
KAIROS_DATA_DIR="$work/restored" "$KAIROS" restore "$work/backup"
KAIROS_DATA_DIR="$work/restored" "$KAIROS" ledger-verify
echo "restore drill passed in $(($(date +%s) - started))s" >&2
