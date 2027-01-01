#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

CI_DIR="$REPO_ROOT/plugins/Logs/CI_log"
./automatics/sync_logs.sh --no-wait --no-clean

LATEST_RUN_DIR="$(ls -1dt "$CI_DIR"/run_* 2>/dev/null | head -n 1 || true)"
if [[ -n "$LATEST_RUN_DIR" ]]; then
  rm -f "$LATEST_RUN_DIR/latest.log"
  ls -la "$CI_DIR" "$LATEST_RUN_DIR"
else
  ls -la "$CI_DIR"
fi