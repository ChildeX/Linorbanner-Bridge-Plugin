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
CLEAN_FIRST=0
RUN_LIMIT=10
ONLY_HEAD_COMMIT=0
POLL_SECONDS=10
MAX_WAIT_SECONDS=600
REPO_FLAG=()

usage() {
  cat <<'EOF'
Uso: ./automatics/sync_logs.sh [opciones]

Opciones:
  --clean             Borra subcarpetas run_* previas antes de sincronizar
  --no-wait           No espera a que terminen runs en curso
  --limit N           Cantidad de runs recientes a revisar por workflow (default: 10)
  --head-only         Descarga solo los runs cuyo headSha coincide con HEAD actual
  --repo owner/repo   Repositorio objetivo para gh
  --poll N            Segundos entre consultas (default: 10)
  --timeout N         Espera máxima en segundos (default: 600)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --clean)
      CLEAN_FIRST=1
      shift
      ;;
    --no-wait)
      WAIT_FOR_COMPLETION=0
      shift
      ;;
    --limit)
      RUN_LIMIT="$2"
      shift 2
      ;;
    --head-only)
      ONLY_HEAD_COMMIT=1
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

list_runs_json() {
  local wf_name="$1"
  gh run list "${REPO_FLAG[@]}" --workflow "$wf_name" --limit "$RUN_LIMIT" \
    --json databaseId,status,conclusion,headSha,createdAt,url 2>/dev/null || echo "[]"
}

wait_workflow_if_running() {
  local wf_name="$1"
  local elapsed=0

  if [[ "$WAIT_FOR_COMPLETION" -eq 0 ]]; then
    return 0
  fi

  while true; do
    local parsed status run_id
    parsed="$(list_runs_json "$wf_name" | run_py -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    data = []
if isinstance(data, list) and data:
    r = data[0]
    print(f"{r.get(\"databaseId\", \"\")}\t{r.get(\"status\", \"\")}")
')"
    run_id="${parsed%%$'\t'*}"
    status="${parsed#*$'\t'}"

    if [[ -z "$run_id" || ( "$status" != "in_progress" && "$status" != "queued" && "$status" != "waiting" ) ]]; then
      break
    fi

    if (( elapsed >= MAX_WAIT_SECONDS )); then
      echo "[sync_logs] Tiempo de espera agotado para '$wf_name' (run $run_id)." >&2
      break
    fi

    echo "[sync_logs] '$wf_name' (run $run_id) en estado '$status'. Esperando ${POLL_SECONDS}s..."
    sleep "$POLL_SECONDS"
    elapsed=$((elapsed + POLL_SECONDS))
  done
}

build_combined_latest_log() {
  local flow="$1"
  local run_id="$2"
  local head_sha="$3"
  local run_dir="$4"
  local latest_path="$5"

  local tmp_latest
  tmp_latest="$(mktemp)"
  {
    echo "=== FLOW: $flow | RUN_ID: $run_id | HEAD_SHA: $head_sha | GENERATED_AT: $(date -u '+%Y-%m-%dT%H:%M:%SZ') ==="
    echo ""
    local found=0
    while IFS= read -r -d '' log_file; do
      found=1
      echo "----- FILE: $(basename "$log_file") -----"
      cat "$log_file"
      echo ""
      echo ""
    done < <(find "$run_dir" -maxdepth 1 -type f -name "*.log" ! -name "latest.log" -print0 | sort -z)
    if [[ "$found" -eq 0 ]]; then
      echo "(Sin archivos .log en $run_dir)"
    fi
  } > "$tmp_latest"
  mv -f "$tmp_latest" "$latest_path"
}

sync_runs_for_flow() {
  local flow="$1"
  local wf_name="$2"
  local dest_dir="$3"
  local head_sha_actual
  head_sha_actual="$(git rev-parse HEAD 2>/dev/null || echo "")"

  local slug
  slug="$(gh repo view "${REPO_FLAG[@]}" --json nameWithOwner -q .nameWithOwner | tr -d '\r')"

  local runs_tsv
  runs_tsv="$(list_runs_json "$wf_name" | run_py -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    data = []
for r in data:
    rid = r.get("databaseId", "")
    sha = (r.get("headSha") or "")[:7]
    full_sha = r.get("headSha") or ""
    status = r.get("status", "")
    conclusion = r.get("conclusion") or ""
    print(f"{rid}\t{sha}\t{full_sha}\t{status}\t{conclusion}")
' | tr -d '\r')"

  if [[ -z "$runs_tsv" ]]; then
    echo "[sync_logs][$flow] No se encontraron runs."
    return 0
  fi

  local newest_run_id=""
  local newest_sha=""
  local newest_run_dir=""

  while IFS=$'\t' read -r run_id short_sha full_sha status conclusion; do
    [[ -z "$run_id" ]] && continue
    if [[ "$ONLY_HEAD_COMMIT" -eq 1 && -n "$head_sha_actual" && "$full_sha" != "$head_sha_actual" ]]; then
      continue
    fi

    local folder_name="run_${run_id}"
    [[ -n "$short_sha" ]] && folder_name="run_${run_id}_${short_sha}"
    local run_dir="$dest_dir/$folder_name"

    if [[ -z "$newest_run_id" ]]; then
      newest_run_id="$run_id"
      newest_sha="$short_sha"
      newest_run_dir="$run_dir"
    fi

    # Si ya existe esta carpeta con logs y el run terminó, no re-descargamos innecesariamente
    if [[ -d "$run_dir" && "$status" == "completed" ]] && find "$run_dir" -maxdepth 1 -type f -name "*.log" | grep -q .; then
      continue
    fi

    mkdir -p "$run_dir"

    local artifacts_json
    artifacts_json="$(gh api "repos/${slug}/actions/runs/${run_id}/artifacts" 2>/dev/null || echo '{"artifacts":[]}')"

    local artifact_names=()
    while IFS= read -r art_name; do
      art_name="${art_name//$'\r'/}"
      [[ -n "$art_name" ]] && artifact_names+=("$art_name")
    done < <(printf '%s' "$artifacts_json" | run_py -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    data = {}
for art in data.get("artifacts") or []:
    if not art.get("expired") and art.get("name"):
        print(art["name"])
' | tr -d '\r')

    local tmp_dir
    tmp_dir="$(mktemp -d)"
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
      if gh run download "${REPO_FLAG[@]}" "$run_id" -n "$art" -D "$art_tmp" >/dev/null 2>&1; then
        find "$art_tmp" -type f -name "*.log" ! -name "latest.log" -exec cp -f {} "$run_dir/" \;
        downloaded=1
      fi
    done

    rm -rf "$tmp_dir"

    if [[ "$downloaded" -eq 0 ]]; then
      {
        echo "RUN_ID=$run_id"
        echo "HEAD_SHA=$full_sha"
        echo "STATUS=$status"
        echo "CONCLUSION=$conclusion"
      } > "$run_dir/run_meta.log"
    fi

    echo "[sync_logs][$flow] Listo $folder_name (status=$status, conclusion=$conclusion)."
  done <<< "$runs_tsv"

  if [[ -n "$newest_run_id" && -d "$newest_run_dir" ]]; then
    build_combined_latest_log "$flow" "$newest_run_id" "$newest_sha" "$newest_run_dir" "$dest_dir/latest.log"
    printf '%s\n' "$newest_run_id" > "$STATE_DIR/last_${flow}_run.txt"
    echo "[sync_logs][$flow] latest.log actualizado desde $(basename "$newest_run_dir")."
  fi
}

resolve_python
ensure_gh_path

if [[ "$CLEAN_FIRST" -eq 1 ]]; then
  echo "[sync_logs] Limpiando carpetas previas en CI_log y RLS_log..."
  clean_logs_dir "$CI_DIR"
  clean_logs_dir "$RLS_DIR"
fi

wait_workflow_if_running "$CI_WORKFLOW"
wait_workflow_if_running "$RLS_WORKFLOW"

sync_runs_for_flow "CI" "$CI_WORKFLOW" "$CI_DIR"
sync_runs_for_flow "RLS" "$RLS_WORKFLOW" "$RLS_DIR"