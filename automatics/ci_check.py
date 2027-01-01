import argparse
import io
import re
import subprocess
import sys
from pathlib import Path

from log_manager import cleanup_old_logs, write_log
import re
INTERNAL_PATTERNS = (re.compile(r"\b(cargo|changelog|ci|workflow|runner|hook|script|toml)\b", re.IGNORECASE),)

def _resolve_file(repo_root, rel_path):
    root = Path(repo_root)
    candidate = root / rel_path
    if candidate.exists():
        return candidate
    parts = Path(rel_path).parts
    if len(parts) >= 2 and parts[0].lower() == "plugins":
        alt = root / "plugins" / parts[1].lower() / Path(*parts[2:])
        if alt.exists():
            return alt
    return candidate


HEADER_RE = re.compile(
    r"^## \[(\d+\.\d+\.\d+)\] - Linorbanner v(\d+\.\d+\.\d+) \(LB_(\d+\.\d+\.\d+)\) \d{4}-\d{2}-\d{2}$"
)
ANY_VERSION_HEADER_RE = re.compile(r"^## \[(\d+\.\d+\.\d+)\]")
SECTION_RE = re.compile(r"^### (Added|Changed|Fixed)$")


def parse_semver(version: str) -> tuple[int, int, int]:
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


def configure_utf8_console() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        elif hasattr(stream, "buffer"):
            setattr(
                sys,
                stream_name,
                io.TextIOWrapper(stream.buffer, encoding="utf-8", errors="replace"),
            )


def validate_cargo(cargo_path: Path) -> tuple[bool, str]:
    if not cargo_path.exists():
        return False, f"Falta Cargo.toml en {cargo_path}"
    text = cargo_path.read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"(\d+\.\d+\.\d+)"', text, re.MULTILINE)
    if not match:
        return False, f"Version inválida o ausente en {cargo_path}"
    return True, f"Cargo OK (version={match.group(1)})"


def validate_changelog(
    changelog_path: Path,
    strict_from: str = "0.1.5",
) -> tuple[bool, list[str]]:
    if not changelog_path.exists():
        return False, [f"Falta CHANGELOG.md en {changelog_path}"]

    strict_tuple = parse_semver(strict_from)
    lines = changelog_path.read_text(encoding="utf-8").splitlines()
    errors: list[str] = []
    headers_found = 0
    current_version: tuple[int, int, int] | None = None

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("## ["):
            headers_found += 1
            ver_match = ANY_VERSION_HEADER_RE.match(stripped)
            current_version = parse_semver(ver_match.group(1)) if ver_match else None

            if current_version is None or current_version >= strict_tuple:
                m = HEADER_RE.match(stripped)
                if not m:
                    errors.append(f"Línea {idx}: encabezado inválido -> {stripped}")
                elif len({m.group(1), m.group(2), m.group(3)}) != 1:
                    errors.append(f"Línea {idx}: versiones desalineadas -> {stripped}")
            continue

        if current_version is not None and current_version < strict_tuple:
            continue

        if stripped.startswith("### ") and not SECTION_RE.match(stripped):
            errors.append(f"Línea {idx}: sección no permitida -> {stripped}")
        elif stripped.startswith("- ") and (any(pat.search(stripped) for pat in INTERNAL_PATTERNS) if isinstance(INTERNAL_PATTERNS, (tuple, list, set)) else INTERNAL_PATTERNS.search(stripped)):
            errors.append(f"Línea {idx}: nota interna filtrable en changelog -> {stripped}")

    if headers_found == 0:
        errors.append("No se encontró ningún bloque de versión '## [X.Y.Z] - ...'")

    return len(errors) == 0, errors


def run_cargo_check(cargo_path: Path) -> tuple[bool, str]:
    cmd = ["cargo", "check", "--manifest-path", str(cargo_path), "--offline"]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
    except FileNotFoundError:
        return True, "cargo no encontrado en PATH (omitido en local)"
    except subprocess.TimeoutExpired:
        return False, "cargo check excedió el tiempo límite (300s)"

    output = (proc.stdout + "\n" + proc.stderr).strip()
    return proc.returncode == 0, output or f"exit={proc.returncode}"


def main() -> None:
    configure_utf8_console()

    parser = argparse.ArgumentParser(description="Validador CI y log para Linorbanner")
    parser.add_argument("--cargo", default=None)
    parser.add_argument("--changelog", default=None)
    parser.add_argument("--strict-from", default="0.1.5")
    parser.add_argument("--skip-cargo", action="store_true")
    parser.add_argument("--keep-logs", type=int, default=10)
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    cargo_path = _resolve_file(repo_root, args.cargo)
    changelog_path = _resolve_file(repo_root, args.changelog)

    cargo_ok, cargo_msg = validate_cargo(cargo_path)
    changelog_ok, changelog_errors = validate_changelog(
        changelog_path,
        strict_from=args.strict_from,
    )

    if args.skip_cargo:
        cargo_check_ok, cargo_check_msg = True, "cargo check omitido (--skip-cargo)"
    else:
        cargo_check_ok, cargo_check_msg = run_cargo_check(cargo_path)

    all_ok = cargo_ok and changelog_ok and cargo_check_ok
    report_lines = [
        f"STATUS: {'PASS' if all_ok else 'FAIL'}",
        f"CARGO: {cargo_msg}",
        f"CHANGELOG: {'OK' if changelog_ok else 'FAIL'}",
        *[f"  - {err}" for err in changelog_errors],
        f"CARGO_CHECK: {'OK' if cargo_check_ok else 'FAIL'}",
        cargo_check_msg,
    ]
    log_path = write_log("CI", "\n".join(report_lines), label="check")
    removed = cleanup_old_logs("CI", keep_last=args.keep_logs)

    print("\n".join(report_lines))
    print(f"Log CI: {log_path} (limpiados: {removed})")

    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    main()