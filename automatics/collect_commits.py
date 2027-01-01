import argparse
import re
import subprocess
import sys
from pathlib import Path

CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|chore|ci|docs|refactor|perf|build|test)(\([^)]+\))?!?:\s*(.+)$",
    re.IGNORECASE,
)

INTERNAL_PREFIXES = (
    ".github/",
    "automatics/",
    "__pycache__/",
    "plugins/Logs/",
)


def git_output(repo: Path, args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or proc.stderr or "").strip()
    return proc.returncode, out


def resolve_base_ref(repo: Path, since: str, prefix: str) -> str | None:
    if since.strip():
        return since.strip()
    rc, tag = git_output(repo, ["describe", "--tags", "--match", f"{prefix}*", "--abbrev=0"])
    if rc == 0 and tag:
        return tag.splitlines()[-1].strip()
    return None


def read_commits(repo: Path, base_ref: str | None) -> list[dict[str, object]]:
    rev_range = f"{base_ref}..HEAD" if base_ref else "HEAD"
    rc, raw = git_output(
        repo,
        ["log", rev_range, "--no-merges", "--pretty=format:%H%x1e%h%x1e%aI%x1e%s%x1e%b%x1f"],
    )
    if rc != 0:
        raise RuntimeError(f"git log falló ({rev_range}): {raw}")

    commits: list[dict[str, object]] = []
    for record in raw.split("\x1f"):
        record = record.strip()
        if not record:
            continue
        parts = record.split("\x1e")
        full_sha = parts[0].strip() if len(parts) > 0 else ""
        short_sha = parts[1].strip() if len(parts) > 1 else ""
        date = parts[2].strip()[:10] if len(parts) > 2 else ""
        subj = parts[3].strip() if len(parts) > 3 else ""
        body = parts[4].strip() if len(parts) > 4 else ""

        _, files_raw = git_output(repo, ["show", "--pretty=format:", "--name-only", full_sha])
        files = [f.strip().replace("\\", "/") for f in files_raw.splitlines() if f.strip()]

        commits.append(
            {
                "sha": short_sha,
                "date": date,
                "subj": subj,
                "body": body,
                "files": files,
            }
        )
    return commits


def classify_commit(subj: str, files: list[str]) -> tuple[str, str]:
    match = CONVENTIONAL_RE.match(subj)
    if match:
        kind = match.group(1).lower()
        msg = match.group(3).strip()
        if kind == "feat":
            return "Added", msg
        if kind == "fix":
            return "Fixed", msg
        return "Changed", msg

    lower = subj.lower()
    if any(k in lower for k in ("fix", "error", "bug", "fallo")):
        return "Fixed", subj
    if any(k in lower for k in ("add", "new", "feat", "autom", "sync", "collect")):
        return "Added", subj
    if files:
        return "Changed", subj
    return "Other", subj


def filter_public_files(files: list[str]) -> list[str]:
    result: list[str] = []
    for f in files:
        if f.startswith(INTERNAL_PREFIXES) or "/__pycache__/" in f or f.endswith(".pyc"):
            continue
        result.append(f)
    return result


def group_commits(commits: list[dict[str, object]], include_files: bool) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {"Added": [], "Changed": [], "Fixed": [], "Other": []}
    for c in commits:
        sha = str(c["sha"])
        date = str(c["date"])
        subj = str(c["subj"])
        files = list(c["files"])  # type: ignore[arg-type]

        section, msg = classify_commit(subj, files)
        entry = f"{msg} (`{sha}`, {date})"

        if include_files:
            public_files = filter_public_files(files)
            if public_files:
                shown = ", ".join(f"`{f}`" for f in public_files[:6])
                if len(public_files) > 6:
                    shown += f" (+{len(public_files) - 6} más)"
                entry += f"\n  - Archivos: {shown}"

        groups[section].append(entry)
    return groups


def render_section(groups: dict[str, list[str]]) -> str:
    lines = ["## [Unreleased]", ""]
    for section in ("Added", "Changed", "Fixed", "Other"):
        entries = groups[section]
        if not entries:
            continue
        lines.append(f"### {section}")
        for entry in entries:
            lines.append(f"- {entry}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def update_changelog(changelog_path: Path, block: str) -> None:
    if changelog_path.exists():
        content = changelog_path.read_text(encoding="utf-8")
    else:
        content = "# Changelog\n\n"

    unreleased_re = re.compile(r"^## \[Unreleased\][^\n]*\n.*?(?=^## \[|\Z)", re.MULTILINE | re.DOTALL)
    if unreleased_re.search(content):
        updated = unreleased_re.sub(block + "\n", content, count=1)
    else:
        lines = content.splitlines()
        insert_idx = 1 if lines and lines[0].startswith("# ") else 0
        prefix = "\n".join(lines[:insert_idx]).rstrip()
        rest = "\n".join(lines[insert_idx:]).lstrip()
        parts = [p for p in (prefix, block.strip(), rest) if p]
        updated = "\n\n".join(parts) + "\n"

    changelog_path.write_text(updated, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Recolecta commits e integra ## [Unreleased] limpio.")
    parser.add_argument("--repo", default=".", help="Ruta del repositorio")
    parser.add_argument("--prefix", default="LB_", help="Prefijo de tags si no se pasa --since")
    parser.add_argument("--since", default="", help="Commit SHA, rama o tag base (opcional)")
    parser.add_argument("--out", default="", help="Escribe borrador Markdown en esta ruta")
    parser.add_argument("--update-changelog", action="store_true", help="Actualiza ## [Unreleased] en CHANGELOG.md")
    parser.add_argument("--changelog", default="plugins/Linorbanner/CHANGELOG.md", help="Ruta de CHANGELOG.md")
    parser.add_argument("--include-files", action="store_true", help="Incluye archivos públicos (solo borradores)")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    base_ref = resolve_base_ref(repo, args.since, args.prefix)
    commits = read_commits(repo, base_ref)
    groups = group_commits(commits, include_files=args.include_files)
    block = render_section(groups)

    if args.out:
        out_path = Path(args.out) if Path(args.out).is_absolute() else repo / args.out
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(block, encoding="utf-8")

    if args.update_changelog:
        cl_path = Path(args.changelog) if Path(args.changelog).is_absolute() else repo / args.changelog
        update_changelog(cl_path, block)

    sys.stdout.write(block)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())