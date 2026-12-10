"""YouTube Data API v3: поиск роликов + кеш."""
from __future__ import annotations

import logging
from typing import Any

import requests

from app.config import settings
from app.services.cache_service import get_cached, set_cache, mock_youtube_search

logger = logging.getLogger("gastronomiya.youtube")

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
VIDEOS_URL = "https://www.googleapis.com/youtube/v3/videos"


def search_videos(session, query: str, max_results: int = 5) -> dict[str, Any]:
    """Поиск видео. Без ключа или при ошибке — мок."""
    cache_key = f"yt_search:{query}:{max_results}"
    try:
        cached = get_cached(session, "youtube", cache_key)
        if cached:
            return cached
    except Exception:
        pass

    key = (getattr(settings, "YOUTUBE_API_KEY", "") or "").strip()
    if not key:
        data = mock_youtube_search(query)
        try:
            set_cache(session, "youtube", cache_key, data)
        except Exception:
            pass
        return data

    try:
        r = requests.get(
            SEARCH_URL,
            params={
                "part": "snippet",
                "q": query,
                "type": "video",
                "maxResults": max_results,
                "key": key,
            },
            timeout=12,
        )
        r.raise_for_status()
        data = r.json()
        try:
            set_cache(session, "youtube", cache_key, data)
        except Exception:
            pass
        return data
    except Exception as e:
        logger.warning("YouTube API error: %s — fallback mock", e)
        return mock_youtube_search(query)


def video_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def first_video_id(search_response: dict) -> str | None:
    items = search_response.get("items") or []
    for it in items:
        vid = (it.get("id") or {}).get("videoId")
        if vid:
            return vid
    return None
