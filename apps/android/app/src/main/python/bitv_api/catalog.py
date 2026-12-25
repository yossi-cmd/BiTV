from __future__ import annotations

import asyncio
from typing import Any

from .db import get_season, get_title, recent_titles, upsert_season, upsert_title
from .tmdb import TmdbClient, normalize_details, normalize_season, summarize_item


class CatalogService:
    def __init__(self, tmdb: TmdbClient, conn) -> None:
        self.tmdb = tmdb
        self.conn = conn
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock_for(self, key: str) -> asyncio.Lock:
        if key not in self._locks:
            self._locks[key] = asyncio.Lock()
        return self._locks[key]

    async def home(self) -> dict[str, Any]:
        trending, movies, shows = await asyncio.gather(
            self.tmdb.trending(),
            self.tmdb.popular("movie"),
            self.tmdb.popular("tv"),
        )
        recent = recent_titles(self.conn)
        hero_source = next((item for item in trending if item.get("backdrop_path")), trending[0] if trending else None)
        return {
            "hero": summarize_item(hero_source) if hero_source else None,
            "rows": [
                {"id": "trending", "title": "חם עכשיו", "items": [summarize_item(item) for item in trending[:18]]},
                {"id": "movies", "title": "סרטים פופולריים", "items": [summarize_item(item) for item in movies[:18]]},
                {"id": "shows", "title": "סדרות פופולריות", "items": [summarize_item(item) for item in shows[:18]]},
                {
                    "id": "recent",
                    "title": "נוספו לאחרונה למאגר",
                    "items": [
                        {
                            **item,
                            "poster_url": f"https://image.tmdb.org/t/p/w342{item['poster_path']}" if item.get("poster_path") else None,
                            "backdrop_url": f"https://image.tmdb.org/t/p/w1280{item['backdrop_path']}" if item.get("backdrop_path") else None,
                        }
                        for item in recent
                    ],
                },
            ],
        }

    async def search(self, query: str) -> list[dict[str, Any]]:
        results = await self.tmdb.search_multi(query)
        items = [summarize_item(item) for item in results]
        for item in items[:6]:
            await self.get_title(item["media_type"], item["tmdb_id"], hydrate=False)
        return items

    async def get_title(self, media_type: str, tmdb_id: int, hydrate: bool = True) -> dict[str, Any]:
        cached = get_title(self.conn, media_type, tmdb_id)
        if cached and not hydrate:
            return self._decorate(cached)
        if cached and self._cast_ready(cached) and hydrate:
            return self._decorate(cached)
        lock = self._lock_for(f"{media_type}:{tmdb_id}")
        async with lock:
            cached = get_title(self.conn, media_type, tmdb_id)
            if cached and self._cast_ready(cached):
                return self._decorate(cached)
            details = await self.tmdb.details(media_type, tmdb_id)
            record = normalize_details(media_type, details)
            saved = upsert_title(self.conn, record)
            return self._decorate(saved)

    def _cast_ready(self, title: dict[str, Any]) -> bool:
        cast = (title.get("payload") or {}).get("cast")
        if cast is None:
            return False
        return not cast or all(person.get("id") for person in cast)

    def _decorate(self, title: dict[str, Any]) -> dict[str, Any]:
        payload = title.get("payload") or {}
        return {
            **title,
            "english_title": title.get("english_title") or payload.get("english_title"),
            "poster_url": f"https://image.tmdb.org/t/p/w500{title['poster_path']}" if title.get("poster_path") else None,
            "backdrop_url": f"https://image.tmdb.org/t/p/w1280{title['backdrop_path']}" if title.get("backdrop_path") else None,
        }

    async def get_season(self, tmdb_id: int, season_number: int) -> dict[str, Any]:
        cached = get_season(self.conn, tmdb_id, season_number)
        if cached:
            return {
                **cached,
                "poster_url": f"https://image.tmdb.org/t/p/w342{cached['poster_path']}" if cached.get("poster_path") else None,
            }
        lock = self._lock_for(f"season:{tmdb_id}:{season_number}")
        async with lock:
            cached = get_season(self.conn, tmdb_id, season_number)
            if cached:
                return {
                    **cached,
                    "poster_url": f"https://image.tmdb.org/t/p/w342{cached['poster_path']}" if cached.get("poster_path") else None,
                }
            payload = await self.tmdb.season(tmdb_id, season_number)
            record = normalize_season(tmdb_id, payload)
            saved = upsert_season(self.conn, record)
            return {**saved, "poster_url": record.get("poster_url")}

    async def show_catalog(self, tmdb_id: int) -> dict[str, Any]:
        show = await self.get_title("tv", tmdb_id)
        seasons = []
        for season in (show.get("payload") or {}).get("seasons") or []:
            number = season.get("season_number")
            if not number:
                continue
            details = await self.get_season(tmdb_id, int(number))
            episodes = [
                {
                    "episode_number": episode.get("episode_number"),
                    "name": episode.get("name"),
                }
                for episode in (details.get("payload") or {}).get("episodes") or []
            ]
            seasons.append(
                {
                    "season_number": int(number),
                    "name": details.get("name") or season.get("name"),
                    "episodes": episodes,
                }
            )
        return {"show": show, "seasons": seasons}
