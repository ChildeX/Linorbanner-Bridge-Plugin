import datetime
from pathlib import Path

BASE_LOG_DIR = Path("plugins/Logs")
CI_LOG_DIR = BASE_LOG_DIR / "CI_log"
RLS_LOG_DIR = BASE_LOG_DIR / "RLS_log"


def ensure_log_dirs() -> None:
    CI_LOG_DIR.mkdir(parents=True, exist_ok=True)
    RLS_LOG_DIR.mkdir(parents=True, exist_ok=True)


def write_log(kind: str, content: str, label: str = "run") -> Path:
    """Guarda un log en CI_log o RLS_log con timestamp."""
    ensure_log_dirs()
    target_dir = CI_LOG_DIR if kind.upper() == "CI" else RLS_LOG_DIR
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = target_dir / f"{kind.upper()}_{label}_{timestamp}.log"
    log_path.write_text(content, encoding="utf-8")
    return log_path


def cleanup_old_logs(kind: str, keep_last: int = 10) -> int:
    """Mantiene solo los últimos N logs para no acumular basura local."""
    ensure_log_dirs()
    target_dir = CI_LOG_DIR if kind.upper() == "CI" else RLS_LOG_DIR
    logs = sorted(target_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for old_log in logs[keep_last:]:
        old_log.unlink()
        removed += 1
    return removed