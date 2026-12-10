"""Резервное копирование и восстановление данных в JSON."""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.models import (
    get_session, Establishment, Dish, Recipe, Review, MasterClass, User, Role,
)

logger = logging.getLogger("gastronomiya.backup")

BACKUP_DIR = Path(__file__).resolve().parents[2] / "data" / "backups"
PREFS = Path(__file__).resolve().parents[2] / "data" / "backup_prefs.json"


def backup_dir() -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    return BACKUP_DIR


def load_prefs() -> dict:
    try:
        if PREFS.exists():
            return json.loads(PREFS.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {
        "auto_enabled": True,
        "interval_min": 60,
        "email_enabled": False,
        "smtp_host": "smtp.yandex.ru",
        "smtp_port": 465,
        "smtp_ssl": True,
        "smtp_user": "",
        "smtp_password": "",
        "email_to": "",
        "email_from": "",
    }


def save_prefs(prefs: dict) -> None:
    PREFS.parent.mkdir(parents=True, exist_ok=True)
    PREFS.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")


def _row_est(e) -> dict:
    return {
        "id": e.id, "name": e.name, "address": e.address, "type": e.type,
        "phone": e.phone, "status": e.status, "description": e.description,
        "latitude": float(e.latitude) if e.latitude is not None else None,
        "longitude": float(e.longitude) if e.longitude is not None else None,
        "deleted_at": e.deleted_at.isoformat() if e.deleted_at else None,
    }


def _row_dish(d) -> dict:
    return {
        "id": d.id, "name": d.name, "category": d.category,
        "national_cuisine": d.national_cuisine, "description": d.description,
        "is_traditional": bool(d.is_traditional),
        "establishment_id": d.establishment_id, "status": d.status,
        "deleted_at": d.deleted_at.isoformat() if d.deleted_at else None,
    }


def _row_recipe(r) -> dict:
    return {
        "id": r.id, "dish_id": r.dish_id, "cooking_steps": r.cooking_steps,
        "difficulty": r.difficulty, "cooking_time_min": r.cooking_time_min,
        "ingredients": r.ingredients,
        "deleted_at": r.deleted_at.isoformat() if r.deleted_at else None,
    }


def _row_mc(m) -> dict:
    return {
        "id": m.id, "name": m.name,
        "event_datetime": m.event_datetime.isoformat() if m.event_datetime else None,
        "duration_minutes": m.duration_minutes, "host": m.host,
        "youtube_url": m.youtube_url, "youtube_video_id": m.youtube_video_id,
        "establishment_id": m.establishment_id, "status": m.status,
        "deleted_at": m.deleted_at.isoformat() if m.deleted_at else None,
    }


def _row_review(r) -> dict:
    return {
        "id": r.id, "text": r.text, "rating": r.rating,
        "author_name": r.author_name, "user_id": r.user_id,
        "establishment_id": r.establishment_id, "status": r.status,
        "review_date": str(r.review_date) if r.review_date else None,
        "deleted_at": r.deleted_at.isoformat() if r.deleted_at else None,
    }


def build_payload() -> dict[str, Any]:
    with get_session() as session:
        payload = {
            "created_at": datetime.now().isoformat(),
            "app": "gastronomiya_komi",
            "version": 1,
            "tables": {
                "establishment": [_row_est(e) for e in session.scalars(select(Establishment)).all()],
                "dish": [_row_dish(d) for d in session.scalars(select(Dish)).all()],
                "recipe": [_row_recipe(r) for r in session.scalars(select(Recipe)).all()],
                "master_class": [_row_mc(m) for m in session.scalars(select(MasterClass)).all()],
                "review": [_row_review(r) for r in session.scalars(select(Review)).all()],
                "user": [
                    {
                        "id": u.id, "login": u.login, "full_name": u.full_name,
                        "role_id": u.role_id, "is_blocked": bool(u.is_blocked),
                        "is_active": bool(u.is_active),
                    }
                    for u in session.scalars(select(User)).all()
                ],
                "role": [
                    {"id": r.id, "code": r.code, "name": r.name}
                    for r in session.scalars(select(Role)).all()
                ],
            },
        }
    return payload


def write_backup(path: Path | str | None = None) -> Path:
    """Сохранить JSON-бэкап. Если path=None — в data/backups/."""
    payload = build_payload()
    if path is None:
        path = backup_dir() / f"backup_komi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    else:
        path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # ротация: оставить последние 20 автокопий
    autos = sorted(backup_dir().glob("backup_komi_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in autos[20:]:
        try:
            old.unlink()
        except Exception:
            pass
    logger.info("Backup saved: %s", path)
    return path


def list_backups() -> list[Path]:
    return sorted(backup_dir().glob("backup_komi_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)



def send_backup_email(path: Path | str, prefs: dict | None = None) -> str:
    """Отправить файл backup на почту. Возвращает сообщение об успехе или кидает Exception."""
    import smtplib
    from email.mime.multipart import MIMEMultipart
    from email.mime.base import MIMEBase
    from email.mime.text import MIMEText
    from email import encoders

    prefs = prefs or load_prefs()
    host = (prefs.get("smtp_host") or "").strip()
    port = int(prefs.get("smtp_port") or 465)
    user = (prefs.get("smtp_user") or "").strip()
    password = prefs.get("smtp_password") or ""
    mail_to = (prefs.get("email_to") or user or "").strip()
    mail_from = (prefs.get("email_from") or user or "").strip()
    use_ssl = bool(prefs.get("smtp_ssl", True))

    if not host or not user or not password or not mail_to:
        raise ValueError(
            "Не настроены SMTP: укажите сервер, логин, пароль и адрес получателя "
            "в Настройках → «Почта для backup»."
        )

    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Нет файла: {path}")

    msg = MIMEMultipart()
    msg["From"] = mail_from
    msg["To"] = mail_to
    msg["Subject"] = f"[Гастрономия Коми] Backup {path.name}"
    body = (
        "Автоматическая резервная копия приложения «Гастрономия Коми».\n\n"
        f"Файл: {path.name}\n"
        f"Время: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}\n"
        "Вложение — JSON с данными (заведения, блюда, рецепты и т.д.).\n"
    )
    msg.attach(MIMEText(body, "plain", "utf-8"))

    with open(path, "rb") as f:
        part = MIMEBase("application", "json")
        part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", f'attachment; filename="{path.name}"')
        msg.attach(part)

    if use_ssl:
        with smtplib.SMTP_SSL(host, port, timeout=30) as server:
            server.login(user, password)
            server.sendmail(mail_from, [mail_to], msg.as_string())
    else:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.starttls()
            server.login(user, password)
            server.sendmail(mail_from, [mail_to], msg.as_string())

    logger.info("Backup emailed to %s: %s", mail_to, path.name)
    return f"Отправлено на {mail_to}"
