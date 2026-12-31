import argparse
import datetime
import re
import sys
from pathlib import Path

from log_manager import CI_LOG_DIR, cleanup_old_logs, write_log

FALLBACK_DIRS = [
    Path("."),
    Path("plugins/Linorbanner"),
    Path("plugins/linorbanner"),
    Path("plugins"),
]

INTERNAL_PATTERNS = re.compile(
    r"(cargo\.toml|bump|dependenc|lockfile)",
    re.IGNORECASE,
)


def resolve_repo_file(
    filename: str,
    explicit_path: str | None = None,
    fallback_dirs: list[Path] | None = None,
) -> Path:
    if explicit_path:
        return Path(explicit_path)

    search_dirs = fallback_dirs if fallback_dirs is not None else FALLBACK_DIRS
    for folder in search_dirs:
        candidate = folder / filename
        if candidate.exists():
            return candidate

    root = Path(".")
    for candidate in sorted(root.rglob(filename)):
        parts = set(candidate.parts)
        if {"target", ".git", "node_modules", "__pycache__"} & parts:
            continue
        return candidate

    return root / filename


def check_latest_ci_log(require_cargo_check: bool = False) -> tuple[bool, str]:
    if not CI_LOG_DIR.exists():
        return False, f"No existe el directorio de logs CI: {CI_LOG_DIR}"

    logs = sorted(
        CI_LOG_DIR.glob("*.log"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not logs:
        return False, "No hay archivos en plugins/Logs/CI_log para verificar el test."

    latest = logs[0]
    content = latest.read_text(encoding="utf-8", errors="replace")
    status_ok = re.search(r"^STATUS:\s*PASS\s*$", content, re.MULTILINE) is not None
    cargo_check_ok = re.search(r"^CARGO_CHECK:\s*OK\s*$", content, re.MULTILINE) is not None
    skipped = "cargo check omitido (--skip-cargo)" in content

    if not status_ok:
        return False, f"El último CI_log ({latest.name}) NO tiene STATUS: PASS."
    if not cargo_check_ok:
        return False, f"El último CI_log ({latest.name}) NO tiene CARGO_CHECK: OK."
    if require_cargo_check and skipped:
        return False, f"El último CI_log ({latest.name}) omitió cargo check."

    note = " (con aviso: cargo check omitido)" if skipped else ""
    return True, f"CI_log verificado ({latest.name}): STATUS: PASS, CARGO_CHECK: OK{note}"


def read_current_version(cargo_path: Path) -> str:
    if not cargo_path.exists():
        raise FileNotFoundError(f"No se encontró Cargo.toml en '{cargo_path}'.")
    text = cargo_path.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"(\d+\.\d+\.\d+)"', text, re.MULTILINE)
    if not match:
        raise ValueError(f"No se encontró version en {cargo_path}")
    return match.group(1)


def bump_version(version: str, part: str) -> str:
    major, minor, patch = map(int, version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def ensure_cargo_version(cargo_path: Path, target_version: str) -> str:
    current = read_current_version(cargo_path)
    if current == target_version:
        return f"Cargo.toml ya estaba en {target_version} (sin cambios)"

    text = cargo_path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'^(version\s*=\s*")\d+\.\d+\.\d+(")',
        rf"\g<1>{target_version}\2",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count == 0:
        raise ValueError(f"No se pudo actualizar version en {cargo_path}")
    cargo_path.write_text(updated, encoding="utf-8")
    return f"Cargo.toml actualizado: {current} -> {target_version}"


def filter_public_notes(items: list[str]) -> list[str]:
    return [
        item.strip()
        for item in items
        if item.strip() and not INTERNAL_PATTERNS.search(item)
    ]


def build_entry(
    version: str,
    added: list[str],
    changed: list[str],
    fixed: list[str],
) -> str:
    today = datetime.date.today().strftime("%Y-%m-%d")
    header = f"## [{version}] - Linorbanner v{version} (LB_{version}) {today}"
    sections: list[str] = []

    for title, items in (
        ("Added", added),
        ("Changed", changed),
        ("Fixed", fixed),
    ):
        clean_items = filter_public_notes(items)
        if clean_items:
            bullets = "\n".join(f"- {item}" for item in clean_items)
            sections.append(f"### {title}\n{bullets}")

    if not sections:
        raise ValueError("No hay notas públicas válidas (Added/Changed/Fixed).")

    return f"{header}\n\n" + "\n\n".join(sections) + "\n"


def ensure_changelog_version(changelog_path: Path, version: str, entry: str) -> str:
    changelog_path.parent.mkdir(parents=True, exist_ok=True)
    block = entry.strip() + "\n\n"

    if changelog_path.exists():
        current = changelog_path.read_text(encoding="utf-8")
        if re.search(rf"^## \[{re.escape(version)}\]\b", current, re.MULTILINE):
            return f"CHANGELOG.md ya contenía [{version}] (sin duplicar)"

        if current.startswith("#"):
            first_nl = current.find("\n")
            if first_nl != -1:
                rest = current[first_nl + 1 :].lstrip()
                updated = current[: first_nl + 1] + "\n" + block + rest
            else:
                updated = current + "\n\n" + block
        else:
            updated = block + current.lstrip()
    else:
        updated = "# Changelog\n\n" + block

    changelog_path.write_text(updated, encoding="utf-8")
    return f"CHANGELOG.md actualizado: añadido bloque [{version}]"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Valida CI_log, sincroniza Cargo.toml y CHANGELOG.md y registra en RLS_log"
    )
    parser.add_argument("--bump", choices=["patch", "minor", "major"], default="patch")
    parser.add_argument("--target-version", default=None, help="Fuerza versión exacta (ej. 0.1.5)")
    parser.add_argument("--added", action="append", default=[])
    parser.add_argument("--changed", action="append", default=[])
    parser.add_argument("--fixed", action="append", default=[])
    parser.add_argument("--cargo", default=None)
    parser.add_argument("--changelog", default=None)
    parser.add_argument("--skip-ci-check", action="store_true")
    parser.add_argument("--require-cargo-check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cargo_path = resolve_repo_file("Cargo.toml", args.cargo)
    changelog_path = resolve_repo_file("CHANGELOG.md", args.changelog)

    if args.skip_ci_check:
        ci_ok, ci_msg = True, "Verificación de CI_log omitida (--skip-ci-check)"
    else:
        ci_ok, ci_msg = check_latest_ci_log(require_cargo_check=args.require_cargo_check)

    if not ci_ok:
        err_log = write_log("RLS", f"STATUS=BLOCKED_BY_CI\n{ci_msg}\n", label="ci_fail")
        print(f"ERROR: {ci_msg} Log: {err_log}")
        sys.exit(1)

    old_ver = read_current_version(cargo_path)
    target_ver = (
        args.target_version.strip()
        if args.target_version
        else bump_version(old_ver, args.bump)
    )
    entry = build_entry(target_ver, args.added, args.changed, args.fixed)

    if args.dry_run:
        log_content = (
            "STATUS=DRY_RUN_ONLY (NO MODIFICADO)\n"
            f"CI_CHECK: {ci_msg}\n"
            f"Cargo: {cargo_path} (actual={old_ver}, objetivo={target_ver})\n"
            f"Changelog: {changelog_path}\n\n{entry}"
        )
        log_path = write_log("RLS", log_content, label=f"dryrun_{target_ver}")
        print(f"Dry-run listo (archivos intactos). Log: {log_path}")
        return

    cargo_status = ensure_cargo_version(cargo_path, target_ver)
    changelog_status = ensure_changelog_version(changelog_path, target_ver, entry)

    log_content = (
        "STATUS=APPLIED_OK\n"
        f"CI_CHECK: {ci_msg}\n"
        f"CARGO_RESULT: {cargo_status}\n"
        f"CHANGELOG_RESULT: {changelog_status}\n\n"
        f"{entry}"
    )
    log_path = write_log("RLS", log_content, label=f"applied_{target_ver}")
    cleanup_old_logs("RLS", keep_last=10)

    print(f"OK: {cargo_status} | {changelog_status}")
    print(f"Log RLS: {log_path}")


if __name__ == "__main__":
    main()