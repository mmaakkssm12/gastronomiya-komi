"""Реальный 2GIS Places API + fallback на мок."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional
import logging

import requests

from app.config import settings
from app.services.cache_service import get_cached, set_cache, mock_2gis_search

logger = logging.getLogger("gastronomiya.2gis")

BASE = "https://catalog.api.2gis.com/3.0"


def search_places(
    session,
    query: str,
    city: str = "Сыктывкар",
    *,
    use_cache: bool = True,
) -> dict:
    """Поиск заведений в 2GIS. При ошибке/без ключа — мок."""
    cache_key = f"search:{city.lower()}:{query.lower()}"
    if use_cache:
        cached = get_cached(session, "2gis", cache_key)
        if cached is not None:
            cached = dict(cached)
            cached["_source"] = "cache"
            return cached

    key = getattr(settings, "TWOGIS_API_KEY", "") or ""
    if not key:
        data = mock_2gis_search(query, city)
        data["_source"] = "mock"
        set_cache(session, "2gis", cache_key, data)
        return data

    try:
        # Регион: сначала ищем city id упрощённо через q
        params = {
            "q": f"{query} {city}",
            "key": key,
            "page_size": 10,
            "fields": "items.point,items.address_name,items.name,items.address",
            "type": "branch",
        }
        r = requests.get(f"{BASE}/items", params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        data["_source"] = "api"
        data["fetched_at"] = datetime.utcnow().isoformat()
        data["query"] = query
        data["city"] = city
        set_cache(session, "2gis", cache_key, data)
        logger.info("2GIS API OK: %s items", len(data.get("result", {}).get("items", [])))
        return data
    except Exception as e:
        logger.warning("2GIS API failed (%s), using mock", e)
        data = mock_2gis_search(query, city)
        data["_source"] = f"mock_fallback:{e}"
        set_cache(session, "2gis", cache_key, data)
        return data


def geo_url(lat: float, lon: float) -> str:
    return f"https://2gis.ru/geo/{lon}%2C{lat}"


def search_url(text: str) -> str:
    from urllib.parse import quote
    return f"https://2gis.ru/search/{quote(text)}"
