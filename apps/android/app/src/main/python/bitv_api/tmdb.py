from __future__ import annotations

from typing import Any

import httpx

TMDB_BASE = "https://api.themoviedb.org/3"
IMAGE_BASE = "https://image.tmdb.org/t/p"


class TmdbError(RuntimeError):
    pass


class TmdbClient:
    def __init__(self, token: str) -> None:
        self._token = token
        self._client = httpx.AsyncClient(
            base_url=TMDB_BASE,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/json",
            },
            timeout=20.0,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = await self._client.get(path, params=params)
        if response.status_code >= 400:
            raise TmdbError(f"TMDB HTTP {response.status_code} for {path}")
        return response.json()

    async def search_multi(self, query: str, language: str = "he-IL") -> list[dict[str, Any]]:
        payload = await self._get(
            "/search/multi",
            {"query": query, "language": language, "include_adult": "false"},
        )
        return [
            item
            for item in payload.get("results", [])
            if item.get("media_type") in {"movie", "tv"}
        ]

    async def trending(self, language: str = "he-IL") -> list[dict[str, Any]]:
        payload = await self._get("/trending/all/week", {"language": language})
        return [
            item
            for item in payload.get("results", [])
            if item.get("media_type") in {"movie", "tv"}
        ]

    async def popular(self, media_type: str, language: str = "he-IL") -> list[dict[str, Any]]:
        payload = await self._get(f"/{media_type}/popular", {"language": language})
        results = payload.get("results", [])
        for item in results:
            item["media_type"] = media_type
        return results

    async def details(self, media_type: str, tmdb_id: int, language: str = "he-IL") -> dict[str, Any]:
        details = await self._get(
            f"/{media_type}/{tmdb_id}",
            {
                "language": language,
                "append_to_response": "credits,external_ids,translations",
            },
        )
        english = await self._get(f"/{media_type}/{tmdb_id}", {"language": "en-US"})
        details["_english"] = english
        return details

    async def season(self, tmdb_id: int, season_number: int, language: str = "he-IL") -> dict[str, Any]:
        return await self._get(
            f"/tv/{tmdb_id}/season/{season_number}",
            {"language": language},
        )

    async def person(self, person_id: int, language: str = "he-IL") -> dict[str, Any]:
        details = await self._get(
            f"/person/{person_id}",
            {"language": language, "append_to_response": "combined_credits"},
        )
        english = await self._get(f"/person/{person_id}", {"language": "en-US"})
        details["_english"] = english
        return details


def image_url(path: str | None, size: str = "w500") -> str | None:
    if not path:
        return None
    return f"{IMAGE_BASE}/{size}{path}"


def summarize_item(item: dict[str, Any]) -> dict[str, Any]:
    media_type = item.get("media_type") or ("tv" if item.get("name") else "movie")
    title = item.get("title") or item.get("name")
    original = item.get("original_title") or item.get("original_name")
    date = item.get("release_date") or item.get("first_air_date") or ""
    year = int(date[:4]) if len(date) >= 4 and date[:4].isdigit() else None
    return {
        "media_type": media_type,
        "tmdb_id": int(item["id"]),
        "title": title,
        "original_title": original,
        "year": year,
        "overview": item.get("overview"),
        "poster_path": item.get("poster_path"),
        "backdrop_path": item.get("backdrop_path"),
        "poster_url": image_url(item.get("poster_path"), "w342"),
        "backdrop_url": image_url(item.get("backdrop_path"), "w1280"),
        "vote_average": item.get("vote_average"),
    }


def normalize_details(media_type: str, details: dict[str, Any]) -> dict[str, Any]:
    english = details.get("_english") or {}
    title = details.get("title") or details.get("name") or english.get("title") or english.get("name")
    original = details.get("original_title") or details.get("original_name")
    date = details.get("release_date") or details.get("first_air_date") or ""
    year = int(date[:4]) if len(date) >= 4 and date[:4].isdigit() else None
    external = details.get("external_ids") or {}
    imdb_id = details.get("imdb_id") or external.get("imdb_id")
    credits = details.get("credits") or {}
    cast = [
        {
            "id": person.get("id"),
            "name": person.get("name"),
            "character": person.get("character"),
            "profile_url": image_url(person.get("profile_path"), "w185"),
        }
        for person in (credits.get("cast") or [])[:12]
        if person.get("name")
    ]
    directors = [
        person.get("name")
        for person in (credits.get("crew") or [])
        if person.get("job") in {"Director", "Creator"} and person.get("name")
    ]
    created_by = [person.get("name") for person in details.get("created_by") or [] if person.get("name")]
    seasons = []
    for season in details.get("seasons") or []:
        if season.get("season_number") == 0:
            continue
        seasons.append(
            {
                "season_number": season.get("season_number"),
                "name": season.get("name"),
                "episode_count": season.get("episode_count"),
                "poster_url": image_url(season.get("poster_path"), "w342"),
                "air_date": season.get("air_date"),
            }
        )
    runtime = details.get("runtime")
    if not runtime:
        episode_runtime = details.get("episode_run_time") or []
        runtime = episode_runtime[0] if episode_runtime else None
    return {
        "media_type": media_type,
        "tmdb_id": int(details["id"]),
        "imdb_id": imdb_id,
        "tvdb_id": external.get("tvdb_id"),
        "title": title,
        "original_title": original,
        "english_title": english.get("title") or english.get("name"),
        "year": year,
        "overview": details.get("overview") or english.get("overview"),
        "poster_path": details.get("poster_path"),
        "backdrop_path": details.get("backdrop_path"),
        "poster_url": image_url(details.get("poster_path"), "w500"),
        "backdrop_url": image_url(details.get("backdrop_path"), "w1280"),
        "vote_average": details.get("vote_average"),
        "payload": {
            "genres": [genre.get("name") for genre in details.get("genres") or []],
            "runtime": runtime,
            "cast": cast,
            "directors": directors or created_by,
            "seasons": seasons,
            "season_count": details.get("number_of_seasons"),
            "episode_count": details.get("number_of_episodes"),
            "status": details.get("status"),
            "tmdb_url": f"https://www.themoviedb.org/{media_type}/{details['id']}",
            "imdb_url": f"https://www.imdb.com/title/{imdb_id}" if imdb_id else None,
            "english_title": english.get("title") or english.get("name"),
            "tvdb_id": external.get("tvdb_id"),
        },
    }


def normalize_season(tmdb_show_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    episodes = []
    for episode in payload.get("episodes") or []:
        episodes.append(
            {
                "episode_number": episode.get("episode_number"),
                "name": episode.get("name"),
                "overview": episode.get("overview"),
                "runtime": episode.get("runtime"),
                "still_url": image_url(episode.get("still_path"), "w500"),
                "air_date": episode.get("air_date"),
                "vote_average": episode.get("vote_average"),
            }
        )
    return {
        "tmdb_show_id": tmdb_show_id,
        "season_number": payload.get("season_number"),
        "name": payload.get("name"),
        "overview": payload.get("overview"),
        "poster_path": payload.get("poster_path"),
        "poster_url": image_url(payload.get("poster_path"), "w342"),
        "episode_count": len(episodes),
        "payload": {"episodes": episodes},
    }
