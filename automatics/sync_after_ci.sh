#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

RUN_ID="${1:-53103672463}"
CI_RUN_DIR="$REPO_ROOT/plugins/Logs/CI_log/run_${RUN_ID}"

rm -f "$CI_RUN_DIR/latest.log"
./automatics/sync_logs.sh --no-wait --no-clean
ls -la "$REPO_ROOT/plugins/Logs/CI_log" "$CI_RUN_DIR"