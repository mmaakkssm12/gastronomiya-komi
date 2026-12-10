"""Простая локализация RU/EN."""
from __future__ import annotations

_LANG = "ru"

STRINGS = {
    "ru": {
        "app_title": "Гастрономия Коми",
        "login": "Вход",
        "catalog": "Заведения",
        "dishes": "Блюда",
        "recipes": "Рецепты",
        "mc": "Мастер-классы",
        "search": "Поиск...",
        "save": "Сохранить",
        "cancel": "Отмена",
        "export": "Экспорт",
        "import": "Импорт",
        "settings": "Настройки",
        "users": "Пользователи",
        "audit": "Журнал",
        "sync": "Синхронизация",
        "welcome": "Добро пожаловать",
        "theme": "Тема",
        "language": "Язык",
    },
    "en": {
        "app_title": "Komi Gastronomy",
        "login": "Login",
        "catalog": "Establishments",
        "dishes": "Dishes",
        "recipes": "Recipes",
        "mc": "Master classes",
        "search": "Search...",
        "save": "Save",
        "cancel": "Cancel",
        "export": "Export",
        "import": "Import",
        "settings": "Settings",
        "users": "Users",
        "audit": "Audit log",
        "sync": "Sync",
        "welcome": "Welcome",
        "theme": "Theme",
        "language": "Language",
    },
}


def set_lang(lang: str) -> None:
    global _LANG
    _LANG = lang if lang in STRINGS else "ru"


def get_lang() -> str:
    return _LANG


def t(key: str) -> str:
    return STRINGS.get(_LANG, STRINGS["ru"]).get(key, key)
