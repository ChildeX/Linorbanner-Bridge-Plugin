#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

CI_DIR="$REPO_ROOT/plugins/Logs/CI_log"
RLS_DIR="$REPO_ROOT/plugins/Logs/RLS_log"
STATE_DIR="$REPO_ROOT/.gh_sync_state"
mkdir -p "$CI_DIR" "$RLS_DIR" "$STATE_DIR"

CI_WORKFLOW="CI Build & Test"
RLS_WORKFLOW="Release Linorbanner"

WAIT_FOR_COMPLETION=1
CLEAN_FIRST=1
POLL_SECONDS=10
MAX_WAIT_SECONDS=600

usage() {
  cat <<'EOF'
Uso: ./automatics/sync_logs.sh [--no-wait] [--no-clean] [--repo owner/repo] [--poll N] [--timeout N]

Por defecto limpia logs previos en CI_log y RLS_log (conservando .gitkeep),
descarga los artefactos en subcarpetas run_<id>/ y consolida todos los logs
del run en latest.log fuera de la subcarpeta.
EOF
}

REPO_FLAG=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-wait)
      WAIT_FOR_COMPLETION=0
      shift
      ;;
    --no-clean)
      CLEAN_FIRST=0
      shift
      ;;
    --repo)
      REPO_FLAG=(-R "$2")
      shift 2
      ;;
    --poll)
      POLL_SECONDS="$2"
      shift 2
      ;;
    --timeout)
      MAX_WAIT_SECONDS="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "[sync_logs] Argumento no reconocido: $1" >&2
      usage
      exit 1
      ;;
  esac
done

PYTHON_BIN=""
resolve_python() {
  if command -v python >/dev/null 2>&1; then
    PYTHON_BIN="python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
  elif command -v py >/dev/null 2>&1; then
    PYTHON_BIN="py -3"
  else
    echo "[sync_logs] ERROR: No se encontró python, python3 ni py en PATH." >&2
    exit 1
  fi
}

run_py() {
  if [[ "$PYTHON_BIN" == "py -3" ]]; then
    py -3 "$@"
  else
    "$PYTHON_BIN" "$@"
  fi
}

ensure_gh_path() {
  if ! command -v gh >/dev/null 2>&1; then
    if [[ -d "/c/Program Files/GitHub CLI" ]]; then
      export PATH="$PATH:/c/Program Files/GitHub CLI"
    fi
  fi
  command -v gh >/dev/null 2>&1 || {
    echo "[sync_logs] ERROR: 'gh' no está disponible en PATH." >&2
    exit 1
  }
}

clean_logs_dir() {
  local dir="$1"
  find "$dir" -mindepth 1 ! -name ".gitkeep" -exec rm -rf {} +
}

latest_run_json() {
  local wf_name="$1"
  gh run list "${REPO_FLAG[@]}" --workflow "$wf_name" --limit 1 \
    --json databaseId,status,conclusion,createdAt,updatedAt,url 2>/dev/null || echo "[]"
}

parse_run_field() {
  local json="$1"
  local field="$2"
  printf '%s' "$json" | run_py -c '
import json, sys
field = sys.argv[1]
try:
    data = json.load(sys.stdin)
except Exception:
    data = []
if isinstance(data, list) and data:
    val = data[0].get(field, "")
    print("" if val is None else val)
' "$field" | tr -d '\r'
}

wait_workflow_if_running() {
  local wf_name="$1"
  local elapsed=0

  if [[ "$WAIT_FOR_COMPLETION" -eq 0 ]]; then
    return 0
  fi

  while true; do
    local json status run_id
    json="$(latest_run_json "$wf_name")"
    run_id="$(parse_run_field "$json" "databaseId")"
    status="$(parse_run_field "$json" "status")"

    if [[ -z "$run_id" || ( "$status" != "in_progress" && "$status" != "queued" && "$status" != "waiting" ) ]]; then
      break
    fi

    if (( elapsed >= MAX_WAIT_SECONDS )); then
      echo "[sync_logs] Tiempo de espera agotado para '$wf_name' (run $run_id)." >&2
      break
    fi

    echo "[sync_logs] '$wf_name' (run $run_id) está en estado '$status'. Reintentando en ${POLL_SECONDS}s..."
    sleep "$POLL_SECONDS"
    elapsed=$((elapsed + POLL_SECONDS))
  done
}

parse_active_artifacts() {
  local json="$1"
  printf '%s' "$json" | run_py -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    data = {}
for art in data.get("artifacts") or []:
    if not art.get("expired"):
        name = art.get("name")
        if name:
            print(name)
' | tr -d '\r'
}

build_combined_latest_log() {
  local flow="$1"
  local run_id="$2"
  local run_dir="$3"
  local latest_path="$4"

  local tmp_latest
  tmp_latest="$(mktemp)"
  {
    printf '=== FLOW: %s | RUN_ID: %s | GENERATED_AT: %s ===\n\n' "$flow" "$run_id" "$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
    local found=0
    while IFS= read -r -d '' log_file; do
      found=1
      echo "----- FILE: $(basename "$log_file") -----"
      cat "$log_file"
      printf '\n\n'
    done < <(find "$run_dir" -maxdepth 1 -type f -name "*.log" ! -name "latest.log" -print0 | sort -z)
    if [[ "$found" -eq 0 ]]; then
      printf '(Sin archivos .log en %s)\n' "$run_dir"
    fi
  } > "$tmp_latest"
  mv -f "$tmp_latest" "$latest_path"
}

sync_artifacts_for_run() {
  local flow="$1"          # CI | RLS
  local run_id="$2"
  local dest_dir="$3"
  local state_file="$STATE_DIR/last_${flow}_run.txt"

  if [[ -z "$run_id" ]]; then
    echo "[sync_logs][$flow] No se encontraron ejecuciones."
    return 0
  fi

  local slug
  slug="$(gh repo view "${REPO_FLAG[@]}" --json nameWithOwner -q .nameWithOwner | tr -d '\r')"

  local artifacts_json
  artifacts_json="$(gh api "repos/${slug}/actions/runs/${run_id}/artifacts" 2>/dev/null || echo '{"artifacts":[]}')"

  local artifact_names=()
  while IFS= read -r art_name; do
    art_name="${art_name//$'\r'/}"
    [[ -n "$art_name" ]] && artifact_names+=("$art_name")
  done < <(parse_active_artifacts "$artifacts_json")

  local run_dir="$dest_dir/run_${run_id}"
  mkdir -p "$run_dir"

  if [[ "${#artifact_names[@]}" -eq 0 ]]; then
    echo "[sync_logs][$flow] Run $run_id sin artefactos activos para descargar."
    return 0
  fi

  local tmp_dir
  tmp_dir="$(mktemp -d)"
  trap 'rm -rf "$tmp_dir"' RETURN

  local downloaded=0
  for art in "${artifact_names[@]}"; do
    local art_lower="${art,,}"
    if [[ "$flow" == "CI" && "$art_lower" != *"ci"* && "$art_lower" != *"log"* ]]; then
      continue
    fi
    if [[ "$flow" == "RLS" && "$art_lower" != *"release"* && "$art_lower" != *"rls"* && "$art_lower" != *"log"* ]]; then
      continue
    fi

    local art_tmp="$tmp_dir/$art"
    mkdir -p "$art_tmp"
    printf '[sync_logs][%s] Descargando %s de run %s...\n' "$flow" "$art" "$run_id"
    if gh run download "${REPO_FLAG[@]}" "$run_id" -n "$art" -D "$art_tmp"; then
      find "$art_tmp" -type f -name "*.log" ! -name "latest.log" -a ! -name "latest.log" -exec cp -f {} "$run_dir/" \;
      downloaded=1
    else
      printf '[sync_logs][%s] Aviso: falló la descarga de %s en run %s.\n' "$flow" "$art" "$run_id" >&2
    fi
  done

  if [[ "$downloaded" -eq 1 ]]; then
    build_combined_latest_log "$flow" "$run_id" "$run_dir" "$dest_dir/latest.log"
    printf '%s\n' "$run_id" > "$state_file"
    echo "[sync_logs][$flow] Sincronizado run $run_id -> $run_dir (latest.log consolidado)."
  else
    echo "[sync_logs][$flow] No se copiaron .log nuevos para run $run_id."
  fi
}

resolve_python
ensure_gh_path

if [[ "$CLEAN_FIRST" -eq 1 ]]; then
  echo "[sync_logs] Limpiando logs previos en CI_log y RLS_log..."
  clean_logs_dir "$CI_DIR"
  clean_logs_dir "$RLS_DIR"
fi

wait_workflow_if_running "$CI_WORKFLOW"
wait_workflow_if_running "$RLS_WORKFLOW"

CI_JSON="$(latest_run_json "$CI_WORKFLOW")"
RLS_JSON="$(latest_run_json "$RLS_WORKFLOW")"

CI_RUN_ID="$(parse_run_field "$CI_JSON" "databaseId")"
RLS_RUN_ID="$(parse_run_field "$RLS_JSON" "databaseId")"

sync_artifacts_for_run "CI" "$CI_RUN_ID" "$CI_DIR"
sync_artifacts_for_run "RLS" "$RLS_RUN_ID" "$RLS_DIR"

sed -i 's/printf '\''----- FILE: %s -----\\n'\'' "$(basename "$log_file")"/echo "----- FILE: $(basename "$log_file") -----"/' automatics/sync_logs.sh
sed -i 's/-exec cp -f {} "\$run_dir\/" \\;/-a ! -name "latest.log" -exec cp -f {} "$run_dir\/" \\;/' automatics/sync_logs.sh
sed -n '178,195p' automatics/sync_logs.sh