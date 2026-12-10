"""Сохранение пользовательских фильтров каталога."""
from __future__ import annotations
import json
from pathlib import Path
from app.config import settings

PATH = settings.DATA_DIR / "saved_filters.json"


def load() -> dict:
    if PATH.exists():
        return json.loads(PATH.read_text(encoding="utf-8"))
    return {}


def save_named(name: str, data: dict) -> None:
    all_f = load()
    all_f[name] = data
    PATH.write_text(json.dumps(all_f, ensure_ascii=False, indent=2), encoding="utf-8")


def list_names() -> list[str]:
    return list(load().keys())


def get(name: str) -> dict | None:
    return load().get(name)
