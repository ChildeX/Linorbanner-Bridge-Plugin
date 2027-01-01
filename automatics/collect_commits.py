import argparse
import re
import subprocess
import sys
from pathlib import Path

CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|chore|ci|docs|refactor|perf|build|test)(\([^)]+\))?!?:\s*(.+)$",
    re.IGNORECASE,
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


def read_commits(repo: Path, base_ref: str | None) -> list[tuple[str, str, str]]:
    rev_range = f"{base_ref}..HEAD" if base_ref else "HEAD"
    rc, raw = git_output(repo, ["log", rev_range, "--no-merges", "--pretty=format:%h%x09%aI%x09%s"])
    if rc != 0:
        raise RuntimeError(f"git log falló ({rev_range}): {raw}")

    commits: list[tuple[str, str, str]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 2)
        sha = parts[0].strip()
        date = parts[1].strip()[:10] if len(parts) > 1 else ""
        subj = parts[2].strip() if len(parts) > 2 else ""
        commits.append((sha, date, subj))
    return commits


def group_commits(commits: list[tuple[str, str, str]]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {
        "Added": [],
        "Changed": [],
        "Fixed": [],
        "Other": [],
    }
    for sha, date, subj in commits:
        match = CONVENTIONAL_RE.match(subj)
        if not match:
            groups["Other"].append(f"{subj} (`{sha}`, {date})")
            continue
        kind = match.group(1).lower()
        msg = match.group(3).strip()
        entry = f"{msg} (`{sha}`, {date})"
        if kind == "feat":
            groups["Added"].append(entry)
        elif kind == "fix":
            groups["Fixed"].append(entry)
        else:
            groups["Changed"].append(entry)
    return groups


def render_markdown(base_ref: str | None, groups: dict[str, list[str]]) -> str:
    header = f"## Unreleased (since {base_ref})" if base_ref else "## Unreleased (full history)"
    lines = [header, ""]
    for section in ("Added", "Changed", "Fixed", "Other"):
        entries = groups[section]
        if not entries:
            continue
        lines.append(f"### {section}")
        for entry in entries:
            lines.append(f"- {entry}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Recolecta commits locales desde una ref o tag.")
    parser.add_argument("--repo", default=".", help="Ruta del repositorio")
    parser.add_argument("--prefix", default="LB_", help="Prefijo de tags si no se pasa --since")
    parser.add_argument("--since", default="", help="Commit SHA, rama o tag base (opcional)")
    parser.add_argument("--out", default="", help="Escribe el borrador Markdown en esta ruta")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    base_ref = resolve_base_ref(repo, args.since, args.prefix)
    commits = read_commits(repo, base_ref)
    groups = group_commits(commits)
    markdown = render_markdown(base_ref, groups)

    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = repo / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(markdown, encoding="utf-8")

    sys.stdout.write(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())