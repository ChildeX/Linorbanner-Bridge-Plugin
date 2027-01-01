from __future__ import annotations

import datetime
import shutil
from pathlib import Path

LOGS_ROOT = Path("plugins/Logs")
CI_LOG_DIR = LOGS_ROOT / "CI_log"
RLS_LOG_DIR = LOGS_ROOT / "RLS_log"


def _dir_for(kind: str) -> Path:
    key = kind.strip().upper()
    if key == "CI":
        return CI_LOG_DIR
    if key in ("RLS", "RELEASE"):
        return RLS_LOG_DIR
    raise ValueError(f"Tipo de log no soportado: {kind}")


def write_log(kind: str, content: str, label: str = "run") -> Path:
    log_dir = _dir_for(kind)
    log_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in label)
    prefix = "CI" if kind.strip().upper() == "CI" else "RLS"

    history_path = log_dir / f"{prefix}_{stamp}_{safe_label}.log"
    latest_path = log_dir / "latest.log"

    text = content if content.endswith("\n") else content + "\n"
    history_path.write_text(text, encoding="utf-8")
    shutil.copyfile(history_path, latest_path)
    return history_path


def append_log(kind: str, content: str, label: str = "run") -> Path:
    log_dir = _dir_for(kind)
    log_dir.mkdir(parents=True, exist_ok=True)

    latest_path = log_dir / "latest.log"
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_label = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in label)
    prefix = "CI" if kind.strip().upper() == "CI" else "RLS"

    existing = sorted(
        [p for p in log_dir.glob(f"{prefix}_*.log")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    target = existing[0] if existing else (log_dir / f"{prefix}_{stamp}_{safe_label}.log")

    chunk = content if content.endswith("\n") else content + "\n"
    with target.open("a", encoding="utf-8") as fh:
        fh.write(chunk)
    shutil.copyfile(target, latest_path)
    return target


def cleanup_old_logs(kind: str, keep_last: int = 10) -> int:
    log_dir = _dir_for(kind)
    if not log_dir.exists():
        return 0

    prefix = "CI" if kind.strip().upper() == "CI" else "RLS"
    files = sorted(
        [p for p in log_dir.glob(f"{prefix}_*.log")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed = 0
    for old in files[keep_last:]:
        old.unlink(missing_ok=True)
        removed += 1
    return removed