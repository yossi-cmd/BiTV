from __future__ import annotations

import asyncio
import hashlib
import json
import re
from typing import Any

import httpx

from .config import Settings
from .db import get_file_match, upsert_file_match
from .parse import clean_title, parse_media_text

QUALITY_ORDER = ["2160p", "1080p", "900p", "720p", "480p", "sd", "unknown"]
MATCHER_VERSION = "v5"
SOURCE_PREFIXES = ["לולו סרטים", "לולוסרטים"]


def quality_rank(quality: str | None) -> int:
    value = (quality or "unknown").lower()
    return QUALITY_ORDER.index(value) if value in QUALITY_ORDER else len(QUALITY_ORDER)


def infer_quality(file_name: str | None, caption: str | None, size_bytes: int | None, parsed_quality: str | None) -> str:
    text = f"{file_name or ''} {caption or ''}".lower()
    if parsed_quality in {"2160p", "1080p", "720p", "480p"}:
        return parsed_quality
    if "2160" in text or "4k" in text:
        return "2160p"
    if "1080" in text or "fhd" in text:
        return "1080p"
    if "900" in text:
        return "900p"
    if "720" in text:
        return "720p"
    if "480" in text:
        return "480p"
    if size_bytes and size_bytes < 700 * 1024 * 1024:
        return "sd"
    if size_bytes and size_bytes >= 1200 * 1024 * 1024:
        return "1080p"
    return "unknown"


def cache_key(media_type: str, tmdb_id: int, hit: dict[str, Any]) -> str:
    raw = "|".join(
        [
            MATCHER_VERSION,
            media_type,
            str(tmdb_id),
            str(hit.get("source_key") or ""),
            str(hit.get("message_id") or ""),
            hit.get("file_name") or "",
            hit.get("caption") or "",
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class FileMatcher:
    def __init__(self, settings: Settings, conn) -> None:
        self.settings = settings
        self.conn = conn
        self._client = httpx.AsyncClient(timeout=120.0)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def match(
        self,
        *,
        title: dict[str, Any],
        files: list[dict[str, Any]],
        seasons: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        prepared = [self._prepare(hit) for hit in files]
        cached: dict[str, dict[str, Any]] = {}
        pending: list[dict[str, Any]] = []
        media_type = title["media_type"]
        tmdb_id = int(title["tmdb_id"])
        for item in prepared:
            key = cache_key(media_type, tmdb_id, item)
            item["cache_key"] = key
            cached_match = get_file_match(self.conn, key)
            if cached_match and cached_match.get("matcher") not in {None, "fallback"}:
                cached[key] = cached_match
            else:
                pending.append(item)
                if cached_match:
                    cached[key] = cached_match

        matcher_name = "cache"
        ai_matches: dict[str, dict[str, Any]] = {}
        if pending:
            matcher_name = await self._provider_name()
            if matcher_name != "fallback":
                try:
                    ai_matches = await self._classify_with_ai(matcher_name, title, pending, seasons or [])
                except Exception:
                    matcher_name = "fallback"
                    ai_matches = {}
            for item in pending:
                fallback = self._fallback_match(title, item, seasons or [])
                ai_result = ai_matches.get(item["id"])
                result = self._merge_match(ai_result, fallback) if ai_result else fallback
                result["matcher"] = matcher_name if ai_result else "fallback"
                upsert_file_match(self.conn, item["cache_key"], result, result["matcher"])
                cached[item["cache_key"]] = result

        matched = []
        extras = []
        for item in prepared:
            result = cached[item["cache_key"]]
            merged = {**item, **self._sanitize(result, title, seasons or [])}
            merged["quality"] = item.get("quality") or merged.get("quality") or "unknown"
            if merged.get("belongs") and merged.get("kind") != "other":
                matched.append(merged)
            else:
                extras.append(merged)
        return {
            "matcher": matcher_name if pending else "cache",
            "files": matched,
            "rejected": extras,
        }

    def group(self, files: list[dict[str, Any]], seasons: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        episode_names = {}
        for season in seasons or []:
            for episode in season.get("episodes") or []:
                episode_names[(season.get("season_number"), episode.get("episode_number"))] = episode.get("name")
        buckets: dict[tuple[Any, Any], dict[str, Any]] = {}
        for item in files:
            key = (item.get("season"), item.get("episode"))
            group = buckets.setdefault(
                key,
                {
                    "season": item.get("season"),
                    "episode": item.get("episode"),
                    "episode_name": episode_names.get(key),
                    "kind": item.get("kind") or "episode",
                    "qualities": {},
                },
            )
            quality = item.get("quality") or "unknown"
            group["qualities"].setdefault(quality, []).append(item)
        groups = []
        for group in buckets.values():
            qualities = []
            for quality, sources in group["qualities"].items():
                sources.sort(key=lambda item: item.get("size_bytes") or 0, reverse=True)
                qualities.append({"quality": quality, "sources": sources})
            qualities.sort(key=lambda item: quality_rank(item["quality"]))
            groups.append({**group, "qualities": qualities, "source_count": sum(len(item["sources"]) for item in qualities)})
        groups.sort(key=lambda item: (item.get("season") or 0, item.get("episode") or 0, item.get("kind") or ""))
        return groups

    def _prepare(self, hit: dict[str, Any]) -> dict[str, Any]:
        parsed = parse_media_text(hit.get("file_name"), hit.get("caption"))
        quality = infer_quality(hit.get("file_name"), hit.get("caption"), hit.get("size_bytes"), parsed.quality or hit.get("quality"))
        return {
            **hit,
            "id": f"{hit.get('source_key')}:{hit.get('message_id')}",
            "season": hit.get("season") if hit.get("season") is not None else parsed.season,
            "episode": hit.get("episode") if hit.get("episode") is not None else parsed.episode,
            "quality": quality,
            "year": hit.get("year") if hit.get("year") is not None else parsed.year,
        }

    def _fallback_match(self, title: dict[str, Any], item: dict[str, Any], seasons: list[dict[str, Any]]) -> dict[str, Any]:
        belongs = self._looks_related(title, item)
        kind = "movie" if title.get("media_type") == "movie" else "episode"
        if title.get("media_type") == "tv" and item.get("season") is None and item.get("episode") is None:
            kind = "movie" if self._looks_like_movie(item) else "episode"
        result = {
            "belongs": belongs,
            "kind": kind if belongs else "other",
            "season": item.get("season") if title.get("media_type") == "tv" else None,
            "episode": item.get("episode") if title.get("media_type") == "tv" else None,
            "quality": item.get("quality") or "unknown",
        }
        return self._sanitize(result, title, seasons)

    def _sanitize(self, result: dict[str, Any], title: dict[str, Any], seasons: list[dict[str, Any]]) -> dict[str, Any]:
        quality = str(result.get("quality") or "unknown").lower()
        if quality not in QUALITY_ORDER:
            quality = infer_quality(None, quality, None, None)
        season = result.get("season")
        episode = result.get("episode")
        kind = result.get("kind") or ("movie" if title.get("media_type") == "movie" else "episode")
        belongs = bool(result.get("belongs"))
        if title.get("media_type") == "movie":
            season = None
            episode = None
            kind = "movie" if belongs else "other"
        elif belongs and seasons:
            valid = {
                (season_item.get("season_number"), episode_item.get("episode_number"))
                for season_item in seasons
                for episode_item in season_item.get("episodes") or []
            }
            if episode == 0:
                kind = "extra"
            elif season is None or episode is None or (season, episode) not in valid:
                belongs = False
                kind = "other"
        return {
            "belongs": belongs,
            "kind": kind,
            "season": season,
            "episode": episode,
            "quality": quality,
            "matcher": result.get("matcher"),
        }

    def _looks_related(self, title: dict[str, Any], item: dict[str, Any]) -> bool:
        haystacks = [
            self._strip_source_prefix(self._normalize(part))
            for part in [item.get("file_name"), item.get("caption")]
            if part
        ]
        names = [
            clean_title(title.get("title") or ""),
            clean_title(title.get("original_title") or ""),
            clean_title(title.get("english_title") or ""),
            clean_title((title.get("payload") or {}).get("english_title") or ""),
        ]
        for haystack in haystacks:
            for name in names:
                needle = self._normalize(name)
                if not needle:
                    continue
                if haystack.startswith(needle):
                    return True
                tokens = [token for token in needle.split() if len(token) > 2]
                head = " ".join(haystack.split()[: max(4, len(tokens) + 1)])
                if tokens and sum(1 for token in tokens if token in head) >= max(1, len(tokens) - 1):
                    return True
        return False

    def _strip_source_prefix(self, value: str) -> str:
        text = value
        for prefix in SOURCE_PREFIXES:
            normalized = self._normalize(prefix)
            if text.startswith(normalized):
                text = text[len(normalized) :].strip()
        return text

    def _looks_like_movie(self, item: dict[str, Any]) -> bool:
        text = self._normalize(" ".join(part for part in [item.get("file_name"), item.get("caption")] if part))
        return any(token in text for token in ["סרט", "movie", "film"])

    def _normalize(self, value: str) -> str:
        value = value.lower().replace("_", " ")
        value = re.sub(r"[^\w\s]+", " ", value, flags=re.UNICODE)
        return re.sub(r"\s+", " ", value).strip()

    async def active_provider(self) -> str:
        return await self._provider_name()

    def _merge_match(self, ai_result: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
        merged = {**fallback, **{key: value for key, value in ai_result.items() if value is not None}}
        if merged.get("season") is None:
            merged["season"] = fallback.get("season")
        if merged.get("episode") is None:
            merged["episode"] = fallback.get("episode")
        if not merged.get("quality") or merged.get("quality") == "unknown":
            merged["quality"] = fallback.get("quality") or "unknown"
        if not fallback.get("belongs"):
            merged["belongs"] = False
            merged["kind"] = "other"
        return merged

    async def _provider_name(self) -> str:
        requested = self.settings.ai_provider
        if requested == "fallback":
            return "fallback"
        if self.settings.gemini_api_key:
            return "gemini"
        return "fallback"

    async def _classify_with_ai(
        self,
        provider: str,
        title: dict[str, Any],
        files: list[dict[str, Any]],
        seasons: list[dict[str, Any]],
    ) -> dict[str, dict[str, Any]]:
        matches: dict[str, dict[str, Any]] = {}
        for index in range(0, len(files), 35):
            batch = files[index : index + 35]
            payload = await self._call_provider(provider, self._prompt(title, batch, seasons))
            for item in payload.get("files") or []:
                file_id = str(item.get("id") or "")
                if file_id:
                    matches[file_id] = item
        return matches

    def _prompt(self, title: dict[str, Any], files: list[dict[str, Any]], seasons: list[dict[str, Any]]) -> str:
        catalog = {
            "media_type": title.get("media_type"),
            "tmdb_id": title.get("tmdb_id"),
            "title": title.get("title"),
            "original_title": title.get("original_title"),
            "english_title": title.get("english_title") or (title.get("payload") or {}).get("english_title"),
            "year": title.get("year"),
            "seasons": [
                {
                    "season_number": season.get("season_number"),
                    "episodes": [
                        {
                            "episode_number": episode.get("episode_number"),
                            "name": episode.get("name"),
                        }
                        for episode in season.get("episodes") or []
                    ],
                }
                for season in seasons
            ],
        }
        compact_files = [
            {
                "id": item["id"],
                "file_name": item.get("file_name"),
                "caption": item.get("caption"),
                "size_bytes": item.get("size_bytes"),
                "mime_type": item.get("mime_type"),
            }
            for item in files
        ]
        return (
            "You classify media filenames for one TMDB title. "
            "Return JSON only with this shape: "
            '{"files":[{"id":"...","belongs":true,"kind":"episode|movie|extra|other","season":1,"episode":2,"quality":"1080p"}]}. '
            "Rules: belongs is true only if the file is this movie or an episode of this series. "
            "A related movie is not an episode of the series. "
            "Use the TMDB season and episode list. "
            "If a file is a trailer, sample, or episode 0, kind is extra. "
            "quality must be one of 2160p, 1080p, 900p, 720p, 480p, sd, unknown. "
            "Different files of the same episode can have different qualities. "
            "Hebrew patterns like ע5פ16 or עונה 5 פרק 16 mean season 5 episode 16. "
            "Numeric patterns like 1-13, 2-01, or 3x05 also mean season and episode.\n"
            f"TMDB:\n{json.dumps(catalog, ensure_ascii=False)}\n"
            f"FILES:\n{json.dumps(compact_files, ensure_ascii=False)}"
        )

    async def _call_provider(self, provider: str, prompt: str) -> dict[str, Any]:
        if provider == "gemini":
            return await self._call_gemini(prompt)
        raise RuntimeError("No AI provider")

    async def _call_gemini(self, prompt: str) -> dict[str, Any]:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.settings.gemini_model}:generateContent"
        )
        last_error: Exception | None = None
        for attempt in range(4):
            try:
                response = await self._client.post(
                    url,
                    headers={"x-goog-api-key": self.settings.gemini_api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
                    },
                )
                if response.status_code == 429:
                    await self._sleep_retry(attempt)
                    continue
                response.raise_for_status()
                text = response.json()["candidates"][0]["content"]["parts"][0]["text"]
                return self._parse_json(text)
            except Exception as exc:
                last_error = exc
                if attempt == 3:
                    break
                await self._sleep_retry(attempt)
        raise RuntimeError("Gemini classification failed") from last_error

    async def _sleep_retry(self, attempt: int) -> None:
        await asyncio.sleep(2 ** attempt)

    def _parse_json(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
            cleaned = re.sub(r"```$", "", cleaned).strip()
        payload = json.loads(cleaned)
        if isinstance(payload, list):
            return {"files": payload}
        return payload
