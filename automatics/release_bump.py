#!/usr/bin/env python3
"""Validador de versión en Cargo.toml y formato de CHANGELOG.md para CI."""

from __future__ import annotations

import argparse
import datetime
import re
import subprocess
import sys
from pathlib import Path

HEADER_RE = re.compile(
    r"^## \[(\d+\.\d+\.\d+)\] - Linorbanner v(\d+\.\d+\.\d+) \((LB_\d+\.\d+\.\d+)\) (\d{4}-\d{2}-\d{2})$"
)
CARGO_VERSION_RE = re.compile(r'(?m)^version\s*=\s*"(\d+\.\d+\.\d+)"')
INTERNAL_PATTERNS = (
    re.compile(r"\b(cargo|changelog|ci|workflow|runner|hook|script|toml)\b", re.IGNORECASE),
)


def find_repo_root(start: Path) -> Path:
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / ".git").exists() or (candidate / "plugins").exists():
            return candidate
    return cur


def resolve_repo_file(repo_root: Path, rel_path: str) -> Path:
    candidate = repo_root / rel_path
    if candidate.exists():
        return candidate
    parts = Path(rel_path).parts
    if len(parts) >= 2 and parts[0].lower() == "plugins":
        alt = repo_root / "plugins" / parts[1].lower() / Path(*parts[2:])
        if alt.exists():
            return alt
    return candidate


def read_cargo_version(cargo_path: Path) -> str | None:
    if not cargo_path.exists():
        return None
    text = cargo_path.read_text(encoding="utf-8")
    package_match = re.search(r"(?ms)^\[package\]\s*\r?\n(.*?)(?=^\[|\Z)", text)
    section = package_match.group(1) if package_match else text
    ver_match = CARGO_VERSION_RE.search(section)
    return ver_match.group(1) if ver_match else None


def check_changelog(changelog_path: Path, expected_version: str | None) -> tuple[bool, list[str]]:
    errors: list[str] = []
    if not changelog_path.exists():
        return False, [f"No existe {changelog_path}"]

    lines = changelog_path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "# Changelog":
        errors.append("Línea 1: debe ser '# Changelog'")

    headers: list[tuple[int, str, str, str, str]] = []
    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("## "):
            match = HEADER_RE.match(stripped)
            if not match:
                errors.append(f"Línea {idx}: encabezado inválido -> {stripped}")
            else:
                ver_a, ver_b, tag, _date = match.groups()
                if ver_a != ver_b or tag != f"LB_{ver_a}":
                    errors.append(f"Línea {idx}: versión/tag inconsistentes -> {stripped}")
                headers.append((idx, ver_a, ver_b, tag, match.group(4)))

    if not headers:
        errors.append("No se encontraron encabezados de versión válidos en CHANGELOG.md")
    elif expected_version and headers[0][1] != expected_version:
        errors.append(
            f"Primer encabezado ({headers[0][1]}) no coincide con Cargo.toml ({expected_version})"
        )

    return len(errors) == 0, errors


def run_cargo_check(cargo_path: Path) -> tuple[bool, str]:
    manifest_dir = cargo_path.parent
    proc = subprocess.run(
        ["cargo", "check", "--manifest-path", str(cargo_path)],
        cwd=str(manifest_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, output.strip()


def write_ci_log(repo_root: Path, lines: list[str]) -> Path:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_dir = repo_root / "plugins" / "Logs" / "CI_log" / "_local_checks"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"CI_{stamp}_check.log"
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return log_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida Cargo.toml y CHANGELOG.md")
    parser.add_argument("--cargo", required=True, help="Ruta a Cargo.toml")
    parser.add_argument("--changelog", required=True, help="Ruta a CHANGELOG.md")
    parser.add_argument("--skip-cargo", action="store_true", help="Omite cargo check")
    args = parser.parse_args()

    repo_root = find_repo_root(Path(__file__))
    cargo_path = resolve_repo_file(repo_root, args.cargo)
    changelog_path = resolve_repo_file(repo_root, args.changelog)

    cargo_ver = read_cargo_version(cargo_path)
    cargo_ok = cargo_ver is not None
    changelog_ok, changelog_errors = check_changelog(changelog_path, cargo_ver)

    cargo_check_ok = True
    cargo_output = ""
    if args.skip_cargo:
        cargo_output = "cargo check omitido (--skip-cargo)"
    else:
        cargo_check_ok, cargo_output = run_cargo_check(cargo_path)

    status_ok = cargo_ok and changelog_ok and cargo_check_ok
    report = [
        f"STATUS: {'OK' if status_ok else 'FAIL'}",
        f"CARGO: {'Cargo OK (version=' + cargo_ver + ')' if cargo_ok else 'FAIL'}",
        f"CHANGELOG: {'OK' if changelog_ok else 'FAIL'}",
        *(f"  - {err}" for err in changelog_errors),
        f"CARGO_CHECK: {'OK' if cargo_check_ok else 'FAIL'}",
        cargo_output,
    ]

    log_path = write_ci_log(repo_root, report)
    report.append(f"Log CI: {log_path.relative_to(repo_root)}")
    print("\n".join(report))

    return 0 if status_ok else 1


if __name__ == "__main__":
    sys.exit(main())