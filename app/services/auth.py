"""
Сервис аутентификации и RBAC
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

import bcrypt
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import User, Role, AuditLog


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def authenticate(session: Session, login: str, password: str) -> Optional[User]:
    """Проверка логина/пароля. Возвращает User или None."""
    stmt = (
        select(User)
        .options(joinedload(User.role))
        .where(
            User.login == login.strip().lower(),
            User.deleted_at.is_(None),
        )
    )
    user = session.scalars(stmt).first()
    if not user:
        return None
    if not user.is_active or user.is_blocked:
        return None
    if not verify_password(password, user.password_hash):
        return None

    # Обновляем время входа
    user.last_login_at = datetime.utcnow()
    session.add(user)

    # Аудит
    log = AuditLog(
        user_id=user.id,
        action="login",
        entity_type="user",
        entity_id=user.id,
    )
    session.add(log)
    session.commit()

    return user


def ensure_default_admin(session: Session) -> None:
    """Создаёт/обновляет пароль admin, если его нет или хэш старый."""
    admin = session.scalars(
        select(User).where(User.login == "admin")
    ).first()

    default_hash = hash_password("admin123")

    if admin is None:
        role = session.scalars(select(Role).where(Role.code == "admin")).first()
        if not role:
            return
        admin = User(
            login="admin",
            email="admin@komi.local",
            password_hash=default_hash,
            full_name="Администратор системы",
            role_id=role.id,
            is_active=True,
        )
        session.add(admin)
        session.commit()
    else:
        # Если пароль ещё не рабочий (старый плейсхолдер) — обновляем
        if not verify_password("admin123", admin.password_hash):
            admin.password_hash = default_hash
            session.add(admin)
            session.commit()


def create_user(
    session: Session,
    login: str,
    password: str,
    full_name: str = "",
    email: str = None,
    role_code: str = "user",
) -> User:
    role = session.scalars(select(Role).where(Role.code == role_code)).first()
    if not role:
        raise ValueError(f"Роль {role_code} не найдена")

    user = User(
        login=login.strip().lower(),
        email=email,
        password_hash=hash_password(password),
        full_name=full_name,
        role_id=role.id,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user
