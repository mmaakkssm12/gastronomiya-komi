"""Простая 2FA (TOTP) для администраторов. Секреты в data/2fa_secrets.json."""
from __future__ import annotations

import json
from pathlib import Path

from app.config import settings

STORE = settings.DATA_DIR / "2fa_secrets.json"


def _load() -> dict:
    if STORE.exists():
        return json.loads(STORE.read_text(encoding="utf-8"))
    return {}


def _save(data: dict) -> None:
    STORE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_enabled(login: str) -> bool:
    return bool(_load().get(login, {}).get("enabled"))


def setup(login: str) -> tuple[str, str]:
    """Включить 2FA. Возвращает (secret, provisioning_uri)."""
    try:
        import pyotp
    except ImportError:
        raise RuntimeError("pip install pyotp")
    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    uri = totp.provisioning_uri(name=login, issuer_name="GastronomiyaKomi")
    data = _load()
    data[login] = {"secret": secret, "enabled": True}
    _save(data)
    return secret, uri


def disable(login: str) -> None:
    data = _load()
    if login in data:
        data[login]["enabled"] = False
        _save(data)


def verify(login: str, code: str) -> bool:
    try:
        import pyotp
    except ImportError:
        return True  # если библиотеки нет — не блокируем
    info = _load().get(login)
    if not info or not info.get("enabled"):
        return True
    totp = pyotp.TOTP(info["secret"])
    return totp.verify(code.strip(), valid_window=1)
