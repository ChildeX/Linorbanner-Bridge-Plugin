#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

BUMP_KIND="${1:-patch}" # patch | minor
DRY_RUN=0
if [[ "${2:-}" == "--dry-run" || "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
fi

CARGO_FILE="plugins/Linorbanner/Cargo.toml"
CHANGELOG_FILE="plugins/Linorbanner/CHANGELOG.md"
PLUGIN_DIR="plugins/Linorbanner"

if [[ ! -f "$CARGO_FILE" ]]; then
  echo "[release_next] ERROR: No existe $CARGO_FILE" >&2
  exit 1
fi

if [[ -n "$(git status --porcelain -- ':!plugins/Logs/CI_log' ':!plugins/Logs/RLS_log' ':!.gh_sync_state')" ]]; then
  echo "[release_next] ERROR: Hay cambios sin commit fuera de Logs/. Haz commit antes de cortar release." >&2
  exit 1
fi

CURRENT_VER="$(python - "$CARGO_FILE" <<'PY'
import re, sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
m = re.search(r'(?m)^version\s*=\s*"(\d+\.\d+\.\d+)(?:\.\d+)?"', text)
if not m:
    raise SystemExit(1)
parts = [int(x) for x in m.group(1).split(".")[:3]]
print(".".join(str(x) for x in parts))
PY
)"

NEXT_VER="$(python - "$CURRENT_VER" "$BUMP_KIND" <<'PY'
import sys
major, minor, patch = [int(x) for x in sys.argv[1].split(".")]
kind = sys.argv[2]
if kind == "minor":
    print(f"{major}.{minor + 1}.0")
elif kind == "patch":
    print(f"{major}.{minor}.{patch + 1}")
else:
    raise SystemExit(f"Modo inválido: {kind}")
PY
)"

TAG="LB_${NEXT_VER}"

if git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null 2>&1 || git ls-remote --tags origin "refs/tags/${TAG}" | grep -q .; then
  echo "[release_next] ERROR: El tag ${TAG} ya existe." >&2
  exit 1
fi

# 1. Organizar logs locales antes de validar
python - <<'PY'
import re
from pathlib import Path

for name in ("CI_log", "RLS_log"):
    d = Path("plugins/Logs") / name
    if not d.exists():
        continue
    for f in list(d.iterdir()):
        if f.is_file() and f.name not in {".gitkeep", "latest.log"}:
            m = re.search(r"run_(\d+)", f.name)
            target = (d / f"run_{m.group(1)}") if m else (d / "_local_checks")
            target.mkdir(parents=True, exist_ok=True)
            dest = target / f.name
            if not dest.exists():
                f.replace(dest)

unreleased = Path("plugins/Logs/RLS_log/unreleased_notes.md")
if unreleased.exists():
    u_dir = Path("plugins/Logs/RLS_log/unreleased")
    u_dir.mkdir(parents=True, exist_ok=True)
    if not (u_dir / unreleased.name).exists():
        unreleased.replace(u_dir / unreleased.name)
PY

# 2. Actualizar Cargo.toml y anteponer bloque en CHANGELOG.md (sin ## [Unreleased])
python - "$CARGO_FILE" "$CHANGELOG_FILE" "$CURRENT_VER" "$NEXT_VER" <<'PY'
import datetime, re, sys
from pathlib import Path

cargo_path = Path(sys.argv[1])
cl_path = Path(sys.argv[2])
cur_ver, next_ver = sys.argv[3], sys.argv[4]
today = datetime.date.today().isoformat()

cargo_txt = cargo_path.read_text(encoding="utf-8")
cargo_txt, n = re.subn(r'(?m)^version\s*=\s*"[^"]+"', f'version = "{next_ver}"', cargo_txt, count=1)
if n != 1:
    raise SystemExit("No se pudo actualizar version en Cargo.toml")
cargo_path.write_text(cargo_txt, encoding="utf-8")

cl_txt = cl_path.read_text(encoding="utf-8") if cl_path.exists() else "# Changelog\n\n"
block = f"## [{next_ver}] - Linorbanner v{next_ver} (LB_{next_ver}) {today}\n\n### Changed\n- Actualización de release desde {cur_ver} con validación previa.\n\n"
if cl_txt.startswith("# Changelog"):
    rest = re.sub(r"^# Changelog\s*", "", cl_txt, count=1)
    cl_path.write_text("# Changelog\n\n" + block + rest.lstrip(), encoding="utf-8")
else:
    cl_path.write_text(block + cl_txt.lstrip(), encoding="utf-8")
PY

# 3. Validar metadata y tests estrictos antes de etiquetar
if [[ -f "automatics/ci_check.py" ]]; then
  python automatics/ci_check.py --cargo "$CARGO_FILE" --changelog "$CHANGELOG_FILE" --skip-cargo
fi

RUSTFLAGS="-D warnings" cargo test --manifest-path "$PLUGIN_DIR/Cargo.toml" --target x86_64-pc-windows-msvc

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[release_next] Dry-run OK: ${CURRENT_VER} -> ${NEXT_VER} (${TAG})."
  exit 0
fi

# 4. Commit + tag + push único (el tag dispara Release Linorbanner)
git add "$CARGO_FILE" "$CHANGELOG_FILE"
if [[ -d "plugins/Logs/RLS_log/unreleased" ]]; then
  git add plugins/Logs/RLS_log/unreleased
fi
git commit -m "chore(release): prepare ${TAG}"
git push origin HEAD
git tag -a "$TAG" -m "Release ${TAG}"
git push origin "$TAG"
echo "[release_next] Publicado ${TAG} (un solo disparador)."