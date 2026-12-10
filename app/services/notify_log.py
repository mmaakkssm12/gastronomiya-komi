"""Журнал уведомлений приложения."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from app.config import settings

LOG_PATH = settings.DATA_DIR / "notifications.jsonl"


def add(title: str, message: str, level: str = "info") -> None:
    import json
    LOG_PATH.parent.mkdir(exist_ok=True)
    row = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "title": title,
        "message": message,
    }
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_last(n: int = 50) -> list[dict]:
    import json
    if not LOG_PATH.exists():
        return []
    lines = LOG_PATH.read_text(encoding="utf-8").strip().splitlines()
    out = []
    for line in lines[-n:]:
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return list(reversed(out))
