#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

FROM_VER="0.1.5.5"
TO_VER="0.1.6"
PUBLISH=0
DISPATCH_WORKFLOW=0
SKIP_CI_CHECK=0
CARGO_FILE="plugins/Linorbanner/Cargo.toml"
CHANGELOG_FILE="plugins/Linorbanner/CHANGELOG.md"

usage() {
  cat <<'EOF'
Uso: ./automatics/prepare_release.sh [FROM_VER] [TO_VER] [--publish] [--dispatch] [--skip-ci-check]

Ejemplos:
  ./automatics/prepare_release.sh 0.1.5.5 0.1.6
  ./automatics/prepare_release.sh 0.1.5.5 0.1.6 --publish
  ./automatics/prepare_release.sh 0.1.5.5 0.1.6 --publish --dispatch
EOF
}

POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --publish)
      PUBLISH=1
      shift
      ;;
    --dispatch)
      DISPATCH_WORKFLOW=1
      shift
      ;;
    --skip-ci-check)
      SKIP_CI_CHECK=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      POSITIONAL+=("$1")
      shift
      ;;
  esac
done

if [[ ${#POSITIONAL[@]} -ge 1 ]]; then
  FROM_VER="${POSITIONAL[0]}"
fi
if [[ ${#POSITIONAL[@]} -ge 2 ]]; then
  TO_VER="${POSITIONAL[1]}"
fi

TAG="LB_${TO_VER}"

# 1. Organizar logs sueltos en subcarpetas antes de validar o publicar
python - <<'PY'
import re
from pathlib import Path

root = Path(".")
for log_dir_name, local_bucket in (("CI_log", "_local_checks"), ("RLS_log", "_local_checks")):
    log_dir = root / "plugins/Logs" / log_dir_name
    if not log_dir.exists():
        continue

    bucket = log_dir / local_bucket
    for item in list(log_dir.iterdir()):
        if not item.is_file() or item.name in {".gitkeep", "latest.log"}:
            continue
        match = re.search(r"run_(\d+)", item.name)
        target_dir = (log_dir / f"run_{match.group(1)}") if match else bucket
        target_dir.mkdir(parents=True, exist_ok=True)
        dest = target_dir / item.name
        if not dest.exists():
            item.replace(dest)

    unreleased_file = root / "plugins/Logs/RLS_log/unreleased_notes.md"
    if unreleased_file.exists():
        u_dir = root / "plugins/Logs/RLS_log/unreleased"
        u_dir.mkdir(parents=True, exist_ok=True)
        dest = u_dir / unreleased_file.name
        if not dest.exists():
            unreleased_file.replace(dest)
PY

# 2. Actualizar versión en Cargo.toml y encabezado en CHANGELOG.md
python - "$CARGO_FILE" "$CHANGELOG_FILE" "$FROM_VER" "$TO_VER" <<'PY'
import re, sys
from pathlib import Path

cargo_path = Path(sys.argv[1])
cl_path = Path(sys.argv[2])
from_ver = sys.argv[3]
to_ver = sys.argv[4]

cargo_text = cargo_path.read_text(encoding="utf-8")
cargo_new, c_count = re.subn(
    rf'(?m)^version\s*=\s*"{re.escape(from_ver)}"',
    f'version = "{to_ver}"',
    cargo_text,
    count=1,
)
if c_count == 0:
    cargo_new, c_count = re.subn(
        r'(?m)^version\s*=\s*"[^"]+"',
        f'version = "{to_ver}"',
        cargo_text,
        count=1,
    )
if c_count == 0:
    raise SystemExit("No se pudo actualizar version en Cargo.toml")
cargo_path.write_text(cargo_new, encoding="utf-8")

if cl_path.exists():
    cl_text = cl_path.read_text(encoding="utf-8")
    cl_new, cl_count = re.subn(
        rf'(?m)^## \[{re.escape(from_ver)}\]',
        f'## [{to_ver}]',
        cl_text,
        count=1,
    )
    if cl_count == 0:
        cl_new = cl_text.replace(f"## [{from_ver}]", f"## [{to_ver}]", 1)
    cl_path.write_text(cl_new, encoding="utf-8")
PY

# 3. Validar antes de commit/tag/release
if [[ "$SKIP_CI_CHECK" -eq 0 && -f "automatics/ci_check.py" ]]; then
  python automatics/ci_check.py --cargo "$CARGO_FILE" --changelog "$CHANGELOG_FILE" --skip-cargo
fi

echo "[prepare_release] Preparado ${FROM_VER} -> ${TO_VER} (${TAG})."

if [[ "$PUBLISH" -eq 0 ]]; then
  echo "[prepare_release] Modo preparación (sin --publish). Revisa 'git diff' y relanza con --publish para commit/tag/push."
  exit 0
fi

# 4. Publicación controlada (--publish)
if git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null 2>&1; then
  echo "[prepare_release] ERROR: El tag ${TAG} ya existe localmente." >&2
  exit 1
fi

if git ls-remote --tags origin "refs/tags/${TAG}" | grep -q .; then
  echo "[prepare_release] ERROR: El tag ${TAG} ya existe en origin." >&2
  exit 1
fi

git add "$CARGO_FILE" "$CHANGELOG_FILE"
if [[ -d "plugins/Logs/RLS_log/unreleased" ]]; then
  git add plugins/Logs/RLS_log/unreleased
fi

if ! git diff --cached --quiet; then
  git commit -m "chore(release): prepare ${TAG}"
  git push origin HEAD
else
  echo "[prepare_release] Sin cambios staged adicionales para commit."
fi

git tag -a "$TAG" -m "Release ${TAG}"
git push origin "$TAG"
echo "[prepare_release] Tag ${TAG} publicado en origin."

if [[ "$DISPATCH_WORKFLOW" -eq 1 ]]; then
  if command -v gh >/dev/null 2>&1; then
    gh workflow run "Release Linorbanner" -f tag="$TAG"
    echo "[prepare_release] Workflow 'Release Linorbanner' disparado para ${TAG}."
  else
    echo "[prepare_release] Aviso: 'gh' no está disponible para disparar el workflow manualmente." >&2
  fi
fi