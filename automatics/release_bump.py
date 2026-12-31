import argparse
import datetime
import re
from pathlib import Path

from log_manager import cleanup_old_logs, write_log

FALLBACK_DIRS = [
    Path("."),
    Path("plugins/Linorbanner"),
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


def read_current_version(cargo_path: Path) -> str:
    if not cargo_path.exists():
        raise FileNotFoundError(
            f"No se encontró Cargo.toml en '{cargo_path}'. Usa --cargo <ruta>."
        )
    text = cargo_path.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"(\d+\.\d+\.\d+)"', text, re.MULTILINE)
    if not match:
        raise ValueError(f"No se encontró el campo version en {cargo_path}")
    return match.group(1)


def bump_version(version: str, part: str) -> str:
    major, minor, patch = map(int, version.split("."))
    if part == "major":
        return f"{major + 1}.0.0"
    if part == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def update_cargo_toml(cargo_path: Path, new_version: str) -> None:
    text = cargo_path.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'^(version\s*=\s*")\d+\.\d+\.\d+(")',
        rf"\g<1>{new_version}\2",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    if count == 0:
        raise ValueError(f"No se pudo actualizar version en {cargo_path}")
    cargo_path.write_text(updated, encoding="utf-8")


def filter_public_notes(items: list[str]) -> list[str]:
    return [
        item.strip()
        for item in items
        if item.strip() and not INTERNAL_PATTERNS.search(item)
    ]


def build_entry(
    new_version: str,
    added: list[str],
    changed: list[str],
    fixed: list[str],
) -> str:
    today = datetime.date.today().strftime("%Y-%m-%d")
    header = f"## [{new_version}] - Linorbanner v{new_version} (LB_{new_version}) {today}"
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
        raise ValueError(
            "No hay notas públicas válidas (Added/Changed/Fixed) tras filtrar internos."
        )

    return f"{header}\n\n" + "\n\n".join(sections) + "\n"


def update_changelog(changelog_path: Path, entry: str) -> None:
    changelog_path.parent.mkdir(parents=True, exist_ok=True)
    block = entry.strip() + "\n\n"

    if changelog_path.exists():
        current = changelog_path.read_text(encoding="utf-8")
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Automatización de versión y CHANGELOG para Linorbanner"
    )
    parser.add_argument(
        "--bump",
        choices=["patch", "minor", "major"],
        default="patch",
    )
    parser.add_argument("--added", action="append", default=[])
    parser.add_argument("--changed", action="append", default=[])
    parser.add_argument("--fixed", action="append", default=[])
    parser.add_argument(
        "--cargo",
        default=None,
        help="Ruta explícita a Cargo.toml",
    )
    parser.add_argument(
        "--changelog",
        default=None,
        help="Ruta explícita a CHANGELOG.md",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo registra el log sin modificar Cargo.toml ni CHANGELOG.md",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cargo_path = resolve_repo_file("Cargo.toml", args.cargo)
    changelog_path = resolve_repo_file("CHANGELOG.md", args.changelog)

    old_ver = read_current_version(cargo_path)
    new_ver = bump_version(old_ver, args.bump)
    entry = build_entry(new_ver, args.added, args.changed, args.fixed)

    if args.dry_run:
        log_content = (
            f"[DRY-RUN] {old_ver} -> {new_ver}\n"
            f"Cargo: {cargo_path}\n"
            f"Changelog: {changelog_path}\n\n"
            f"{entry}"
        )
        log_path = write_log("RLS", log_content, label=f"dryrun_{new_ver}")
        print(f"Dry-run listo ({cargo_path}): {old_ver} -> {new_ver}. Log: {log_path}")
        return

    update_changelog(changelog_path, entry)
    update_cargo_toml(cargo_path, new_ver)
    log_path = write_log(
        "RLS",
        f"Release {old_ver} -> {new_ver}\nCargo: {cargo_path}\n\n{entry}",
        label=f"v{new_ver}",
    )
    cleanup_old_logs("RLS", keep_last=10)
    print(f"Actualizado {old_ver} -> {new_ver}. Log: {log_path}")


if __name__ == "__main__":
    main()