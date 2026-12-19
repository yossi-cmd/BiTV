from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


TMDB_BASE = "https://api.themoviedb.org/3"


class TmdbError(RuntimeError):
    pass


def _request(token: str, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    query = urllib.parse.urlencode(params or {})
    url = f"{TMDB_BASE}{path}"
    if query:
        url = f"{url}?{query}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise TmdbError(f"TMDB HTTP {exc.code} for {path}: {body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise TmdbError(f"TMDB network error for {path}: {exc}") from exc


def search_multi(token: str, query: str, language: str = "he-IL") -> list[dict[str, Any]]:
    payload = _request(
        token,
        "/search/multi",
        {
            "query": query,
            "language": language,
            "include_adult": "false",
        },
    )
    results = []
    for item in payload.get("results", []):
        media_type = item.get("media_type")
        if media_type in {"movie", "tv"}:
            results.append(item)
    return results


def fetch_details(token: str, media_type: str, tmdb_id: int, language: str = "he-IL") -> dict[str, Any]:
    if media_type not in {"movie", "tv"}:
        raise TmdbError(f"Unsupported media type: {media_type}")
    details = _request(
        token,
        f"/{media_type}/{tmdb_id}",
        {
            "language": language,
            "append_to_response": "credits,external_ids",
        },
    )
    english = _request(
        token,
        f"/{media_type}/{tmdb_id}",
        {"language": "en-US"},
    )
    details["_english"] = english
    return details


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
        person.get("name")
        for person in (credits.get("cast") or [])[:8]
        if person.get("name")
    ]
    directors = [
        person.get("name")
        for person in (credits.get("crew") or [])
        if person.get("job") == "Director" and person.get("name")
    ]
    return {
        "media_type": media_type,
        "tmdb_id": int(details["id"]),
        "imdb_id": imdb_id,
        "title": title,
        "original_title": original,
        "year": year,
        "overview": details.get("overview") or english.get("overview"),
        "poster_path": details.get("poster_path"),
        "backdrop_path": details.get("backdrop_path"),
        "vote_average": details.get("vote_average"),
        "payload": {
            "genres": [genre.get("name") for genre in details.get("genres") or []],
            "runtime": details.get("runtime") or details.get("episode_run_time"),
            "cast": cast,
            "directors": directors,
            "seasons": details.get("number_of_seasons"),
            "episodes": details.get("number_of_episodes"),
            "tmdb_url": f"https://www.themoviedb.org/{media_type}/{details['id']}",
            "imdb_url": f"https://www.imdb.com/title/{imdb_id}" if imdb_id else None,
        },
    }
