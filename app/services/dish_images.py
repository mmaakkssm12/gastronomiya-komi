"""Путь к картинке блюда по названию / категории."""
from __future__ import annotations
from pathlib import Path

DISH_DIR = Path(__file__).resolve().parents[1] / "resources" / "dishes"


def image_for_dish(name: str | None = None, category: str | None = None) -> Path:
    """Сначала ищем файл по имени блюда, затем по категории."""
    if name:
        key = name.strip().lower()
        for cand in (DISH_DIR / f"{key}.png", DISH_DIR / f"{key}.jpg", DISH_DIR / f"{key}.jpeg"):
            if cand.exists():
                return cand
        # частичное совпадение
        for p in DISH_DIR.glob("*.png"):
            if p.stem in key or key in p.stem:
                return p
    return image_for_category(category)


def image_for_category(category: str | None) -> Path:
    cat = (category or "default").strip().lower()
    p = DISH_DIR / f"{cat}.png"
    if p.exists():
        return p
    return DISH_DIR / "default.png"
