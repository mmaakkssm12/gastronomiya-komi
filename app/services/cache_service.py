"""
Кеширование ответов внешних API (2GIS, OSM, YouTube)
Без ключей — используем публичные/мок-данные + сохраняем в БД
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import ApiCache


def get_cached(session: Session, provider: str, key: str) -> Optional[dict]:
    """Вернуть данные из кеша, если они ещё валидны."""
    stmt = select(ApiCache).where(
        ApiCache.provider == provider,
        ApiCache.cache_key == key,
    )
    row = session.scalars(stmt).first()
    if row is None:
        return None
    if not row.is_valid():
        return None

    row.hit_count += 1
    session.add(row)
    return row.response_json


def set_cache(
    session: Session,
    provider: str,
    key: str,
    data: dict,
    ttl_seconds: int = None,
    http_status: int = 200,
) -> ApiCache:
    ttl = ttl_seconds or settings.CACHE_TTL_SECONDS
    expires = datetime.utcnow() + timedelta(seconds=ttl)

    stmt = select(ApiCache).where(
        ApiCache.provider == provider,
        ApiCache.cache_key == key,
    )
    row = session.scalars(stmt).first()

    if row:
        row.response_json = data
        row.http_status = http_status
        row.fetched_at = datetime.utcnow()
        row.expires_at = expires
        row.hit_count = 0
    else:
        row = ApiCache(
            provider=provider,
            cache_key=key,
            response_json=data,
            http_status=http_status,
            expires_at=expires,
        )
        session.add(row)

    session.flush()
    return row


def invalidate(session: Session, provider: str = None, key: str = None) -> int:
    """Инвалидация кеша. Возвращает количество удалённых записей."""
    stmt = select(ApiCache)
    if provider:
        stmt = stmt.where(ApiCache.provider == provider)
    if key:
        stmt = stmt.where(ApiCache.cache_key == key)

    rows = session.scalars(stmt).all()
    count = len(rows)
    for r in rows:
        session.delete(r)
    return count


# ---------- Моки внешних API (ключей нет) ----------

def mock_2gis_search(query: str, city: str = "Сыктывкар") -> dict:
    """Имитация ответа 2GIS."""
    return {
        "meta": {"code": 200, "api_version": "3.0", "source": "mock"},
        "result": {
            "items": [
                {
                    "id": "7000000101",
                    "name": f"Этно-кафе «Парма» (по запросу «{query}»)",
                    "address_name": "ул. Коммунистическая, 23",
                    "point": {"lat": 61.6688, "lon": 50.8356},
                    "type": "branch",
                },
                {
                    "id": "7000000102",
                    "name": "Ресторан «Север»",
                    "address_name": "ул. Ленина, 50",
                    "point": {"lat": 61.6701, "lon": 50.8402},
                    "type": "branch",
                },
            ],
            "total": 2,
        },
        "fetched_at": datetime.utcnow().isoformat(),
        "query": query,
        "city": city,
    }


def mock_osm_geocode(address: str) -> dict:
    """Имитация Nominatim / OSM."""
    return {
        "source": "mock_osm",
        "query": address,
        "results": [
            {
                "display_name": f"{address}, Республика Коми, Россия",
                "lat": "61.6688000",
                "lon": "50.8356000",
                "osm_type": "way",
                "osm_id": 123456,
                "importance": 0.7,
            }
        ],
        "fetched_at": datetime.utcnow().isoformat(),
    }


def mock_youtube_search(query: str) -> dict:
    """Имитация YouTube Data API."""
    return {
        "kind": "youtube#searchListResponse",
        "source": "mock",
        "items": [
            {
                "id": {"videoId": "dQw4w9WgXcQ"},
                "snippet": {
                    "title": f"Мастер-класс: {query}",
                    "description": "Видео мастер-класса по коми-кухне (мок)",
                    "channelTitle": "Гастрономия Коми",
                    "publishedAt": "2024-05-01T10:00:00Z",
                },
            }
        ],
        "fetched_at": datetime.utcnow().isoformat(),
        "query": query,
    }
