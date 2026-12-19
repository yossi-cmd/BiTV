from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from .config import DATA_DIR, Settings

CACHE_DIR = DATA_DIR / "subtitles"
CACHE_VERSION = "v2"
USER_AGENT = "BiTV v0.1"
YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
SEQUEL_RE = re.compile(
    r"(?:part|chapter|חלק)\s*(?:two|2|שני|שנייה)|(?:^|[^\d])(?:ii|2)(?:[^\d]|$)",
    re.IGNORECASE,
)
LANGUAGE_NAMES = {
    "he": ["Hebrew", "hebrew", "he"],
    "en": ["English", "english", "en"],
    "ar": ["Arabic", "arabic", "ar"],
    "ru": ["Russian", "russian", "ru"],
    "es": ["Spanish", "spanish", "es"],
    "fr": ["French", "french", "fr"],
}


def cache_path(media_type: str, tmdb_id: int, season: int, episode: int, language: str) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{media_type}-{tmdb_id}-s{season}e{episode}-{language}-{CACHE_VERSION}.vtt"


def normalize_release(value: str | None) -> str:
    text = (value or "").lower()
    text = re.sub(r"[._\-:/\\]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def release_years(value: str | None) -> set[int]:
    return {int(match) for match in YEAR_RE.findall(value or "")}


def title_is_sequel(*titles: str | None) -> bool:
    return any(SEQUEL_RE.search(normalize_release(title)) for title in titles if title)


def release_matches_title(
    release_name: str | None,
    *,
    title: str,
    english_title: str | None,
    year: int | None,
) -> bool:
    if not release_name:
        return True
    years = release_years(release_name)
    if year and years and year not in years:
        return False
    requested_sequel = title_is_sequel(title, english_title)
    release_sequel = title_is_sequel(release_name)
    if requested_sequel != release_sequel and (years or release_sequel or requested_sequel):
        return False
    return True


def decode_subtitle(raw: bytes, encoding: str | None = None) -> str:
    candidates = [encoding, "utf-8-sig", "utf-8", "cp1255", "windows-1255", "iso-8859-8", "cp1252"]
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return raw.decode(candidate)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def srt_to_vtt(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if cleaned.startswith("WEBVTT"):
        return cleaned + "\n"
    cleaned = re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", cleaned)
    cleaned = re.sub(r"(\d{2}:\d{2}),(\d{3})", r"00:\1.\2", cleaned)
    return "WEBVTT\n\n" + cleaned + "\n"


def extract_subtitle_bytes(raw: bytes) -> bytes:
    if raw[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names = [name for name in archive.namelist() if name.lower().endswith((".srt", ".vtt", ".ass"))]
            if not names:
                raise RuntimeError("Subtitle archive is empty")
            return archive.read(names[0])
    return raw


class SubtitleService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = httpx.AsyncClient(timeout=25.0, follow_redirects=True, headers={"User-Agent": USER_AGENT})

    async def aclose(self) -> None:
        await self._client.aclose()

    def providers(self) -> list[str]:
        names = ["subtitledb", "gestdown", "mysubs"]
        if self.settings.opensubtitles_api_key:
            names.append("opensubtitles")
        if self.settings.subdl_api_key:
            names.append("subdl")
        if self.settings.wyzie_api_key:
            names.append("wyzie")
        return names

    async def get_vtt(
        self,
        *,
        media_type: str,
        tmdb_id: int,
        imdb_id: str | None,
        title: str,
        english_title: str | None,
        year: int | None = None,
        runtime: int | None = None,
        season: int = 0,
        episode: int = 0,
        language: str = "he",
    ) -> str:
        language = (language or "he").lower()
        path = cache_path(media_type, tmdb_id, season, episode, language)
        if path.exists():
            return path.read_text(encoding="utf-8")

        errors: list[str] = []
        for finder in (
            self._from_subtitledb,
            self._from_opensubtitles,
            self._from_subdl,
            self._from_wyzie,
            self._from_mysubs,
            self._from_gestdown,
        ):
            try:
                raw, encoding = await finder(
                    media_type=media_type,
                    tmdb_id=tmdb_id,
                    imdb_id=imdb_id,
                    title=title,
                    english_title=english_title,
                    year=year,
                    runtime=runtime,
                    season=season,
                    episode=episode,
                    language=language,
                )
            except Exception as exc:
                errors.append(str(exc))
                continue
            if not raw:
                continue
            text = decode_subtitle(extract_subtitle_bytes(raw), encoding)
            vtt = srt_to_vtt(text)
            path.write_text(vtt, encoding="utf-8")
            return vtt
        raise RuntimeError("לא נמצאו כתוביות")

    async def download_choice(self, choice: dict[str, Any]) -> str:
        raw, encoding = await self._download_choice(choice)
        text = decode_subtitle(extract_subtitle_bytes(raw), encoding or choice.get("encoding"))
        return srt_to_vtt(text)

    async def list_options(
        self,
        *,
        media_type: str,
        tmdb_id: int,
        imdb_id: str | None,
        title: str,
        english_title: str | None,
        year: int | None = None,
        runtime: int | None = None,
        season: int = 0,
        episode: int = 0,
        language: str = "he",
    ) -> list[dict[str, Any]]:
        language = (language or "he").lower()
        kwargs = {
            "media_type": media_type,
            "tmdb_id": tmdb_id,
            "imdb_id": imdb_id,
            "title": title,
            "english_title": english_title,
            "year": year,
            "runtime": runtime,
            "season": season,
            "episode": episode,
            "language": language,
        }
        collected: list[dict[str, Any]] = []
        for loader in (
            self._list_subtitledb,
            self._list_opensubtitles,
            self._list_subdl,
            self._list_wyzie,
            self._list_mysubs,
            self._list_gestdown,
        ):
            try:
                collected.extend(await loader(**kwargs))
            except Exception:
                continue
        automatic = None
        matched = [
            item
            for item in collected
            if release_matches_title(
                item.get("release_name"),
                title=title,
                english_title=english_title,
                year=year,
            )
        ]
        if matched:
            automatic = self._pick_option(matched, year=year, runtime=runtime)
        seen: set[str] = set()
        options = []
        for item in collected:
            key = f"{item['provider']}:{item['subtitle_id']}"
            if key in seen:
                continue
            seen.add(key)
            options.append(
                {
                    **item,
                    "matched": release_matches_title(
                        item.get("release_name"),
                        title=title,
                        english_title=english_title,
                        year=year,
                    ),
                    "automatic": bool(automatic and automatic["provider"] == item["provider"] and automatic["subtitle_id"] == item["subtitle_id"]),
                }
            )
        options.sort(key=lambda item: (not item["automatic"], not item["matched"], item.get("release_name") or ""))
        return options

    async def _from_subtitledb(self, **kwargs: Any) -> tuple[bytes | None, str | None]:
        media_type = kwargs["media_type"]
        language = kwargs["language"]
        if media_type == "tv" and kwargs["season"] and kwargs["episode"]:
            url = (
                f"https://api.thesubtitledb.org/v1/by-tmdb/tv/{kwargs['tmdb_id']}"
                f"/season/{kwargs['season']}/episode/{kwargs['episode']}"
            )
        elif kwargs.get("imdb_id"):
            url = f"https://api.thesubtitledb.org/v1/by-imdb/{kwargs['imdb_id']}"
            if media_type == "tv" and kwargs["season"] and kwargs["episode"]:
                url += f"/season/{kwargs['season']}/episode/{kwargs['episode']}"
        else:
            url = f"https://api.thesubtitledb.org/v1/by-tmdb/{media_type}/{kwargs['tmdb_id']}"
        response = await self._client.get(url, params={"lang": language, "format": "srt", "limit": 20})
        if response.status_code == 404:
            return None, None
        response.raise_for_status()
        items = ((response.json().get("subtitles") or {}).get("items")) or []
        chosen = self._pick_item(
            items,
            title=kwargs["title"],
            english_title=kwargs.get("english_title"),
            year=kwargs.get("year"),
            runtime=kwargs.get("runtime"),
        )
        if not chosen:
            return None, None
        download = await self._client.get(chosen["download_url"])
        download.raise_for_status()
        return download.content, chosen.get("encoding")

    async def _from_opensubtitles(self, **kwargs: Any) -> tuple[bytes | None, str | None]:
        if not self.settings.opensubtitles_api_key:
            return None, None
        params: dict[str, Any] = {"languages": kwargs["language"]}
        if kwargs["media_type"] == "tv":
            params.update(
                {
                    "parent_tmdb_id": kwargs["tmdb_id"],
                    "season_number": kwargs["season"],
                    "episode_number": kwargs["episode"],
                    "type": "episode",
                }
            )
        else:
            params.update({"tmdb_id": kwargs["tmdb_id"], "type": "movie"})
        headers = {
            "Api-Key": self.settings.opensubtitles_api_key,
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        response = await self._client.get(
            "https://api.opensubtitles.com/api/v1/subtitles",
            params=params,
            headers=headers,
        )
        response.raise_for_status()
        chosen = self._pick_item(
            response.json().get("data") or [],
            title=kwargs["title"],
            english_title=kwargs.get("english_title"),
            year=kwargs.get("year"),
            runtime=kwargs.get("runtime"),
        )
        files = ((chosen or {}).get("attributes") or {}).get("files") or []
        if not files:
            return None, None
        download = await self._client.post(
            "https://api.opensubtitles.com/api/v1/download",
            headers={**headers, "Content-Type": "application/json"},
            json={"file_id": files[0]["file_id"], "sub_format": "srt"},
        )
        download.raise_for_status()
        link = download.json().get("link")
        if not link:
            return None, None
        file_response = await self._client.get(link)
        file_response.raise_for_status()
        return file_response.content, "utf-8"

    async def _from_subdl(self, **kwargs: Any) -> tuple[bytes | None, str | None]:
        if not self.settings.subdl_api_key:
            return None, None
        params: dict[str, Any] = {
            "api_key": self.settings.subdl_api_key,
            "tmdb_id": kwargs["tmdb_id"],
            "type": kwargs["media_type"],
            "languages": kwargs["language"].upper(),
            "subs_per_page": 8,
        }
        if kwargs["media_type"] == "tv":
            params["season_number"] = kwargs["season"]
            params["episode_number"] = kwargs["episode"]
        response = await self._client.get("https://api.subdl.com/api/v1/subtitles", params=params)
        response.raise_for_status()
        items = response.json().get("subtitles") or []
        chosen = self._pick_item(
            items,
            title=kwargs["title"],
            english_title=kwargs.get("english_title"),
            year=kwargs.get("year"),
            runtime=kwargs.get("runtime"),
            name_keys=("release_name", "name", "release"),
        )
        if not chosen:
            return None, None
        url = chosen.get("url") or ""
        if url.startswith("/"):
            url = "https://dl.subdl.com" + url
        download = await self._client.get(url)
        download.raise_for_status()
        return download.content, None

    async def _from_wyzie(self, **kwargs: Any) -> tuple[bytes | None, str | None]:
        if not self.settings.wyzie_api_key:
            return None, None
        params: dict[str, Any] = {
            "id": kwargs["tmdb_id"],
            "language": kwargs["language"],
            "format": "srt",
            "key": self.settings.wyzie_api_key,
        }
        if kwargs["media_type"] == "tv":
            params["season"] = kwargs["season"]
            params["episode"] = kwargs["episode"]
        response = await self._client.get("https://sub.wyzie.io/search", params=params)
        response.raise_for_status()
        items = response.json() if isinstance(response.json(), list) else []
        chosen = self._pick_item(
            items,
            title=kwargs["title"],
            english_title=kwargs.get("english_title"),
            year=kwargs.get("year"),
            runtime=kwargs.get("runtime"),
            name_keys=("release", "release_name", "filename", "file_name"),
        )
        if not chosen:
            return None, None
        download = await self._client.get(chosen["url"])
        download.raise_for_status()
        return download.content, chosen.get("encoding")

    async def _from_mysubs(self, **kwargs: Any) -> tuple[bytes | None, str | None]:
        ident = kwargs.get("imdb_id") or kwargs["tmdb_id"]
        params: dict[str, Any] = {"lang": kwargs["language"]}
        if kwargs["media_type"] == "tv":
            params["season"] = kwargs["season"]
            params["episode"] = kwargs["episode"]
        response = await self._client.get(
            f"https://www.mysubs.org/api/v1/titles/{ident}/subtitles",
            params=params,
        )
        if response.status_code == 404:
            return None, None
        response.raise_for_status()
        items = response.json().get("data") or []
        chosen = self._pick_item(
            items,
            title=kwargs["title"],
            english_title=kwargs.get("english_title"),
            year=kwargs.get("year"),
            runtime=kwargs.get("runtime"),
            name_keys=("release", "release_name", "filename", "title", "name"),
        )
        if not chosen:
            return None, None
        url = ((chosen.get("urls") or {}).get("vtt")) or ((chosen.get("urls") or {}).get("srt"))
        if not url:
            return None, None
        download = await self._client.get(url)
        download.raise_for_status()
        return download.content, "utf-8"

    async def _from_gestdown(self, **kwargs: Any) -> tuple[bytes | None, str | None]:
        if kwargs["media_type"] != "tv" or not kwargs["season"] or not kwargs["episode"]:
            return None, None
        show_id = await self._gestdown_show_id(kwargs.get("english_title") or kwargs["title"], kwargs["tmdb_id"])
        if not show_id:
            return None, None
        for language_name in LANGUAGE_NAMES.get(kwargs["language"], [kwargs["language"]]):
            response = await self._client.get(
                "https://api.gestdown.info/subtitles/get/"
                f"{show_id}/{kwargs['season']}/{kwargs['episode']}/{quote(language_name)}"
            )
            if response.status_code in {404, 423}:
                continue
            response.raise_for_status()
            items = [item for item in response.json().get("matchingSubtitles") or [] if item.get("completed")]
            if not items:
                continue
            download_uri = items[0].get("downloadUri") or ""
            url = download_uri if download_uri.startswith("http") else f"https://api.gestdown.info{download_uri}"
            download = await self._client.get(url)
            download.raise_for_status()
            return download.content, "utf-8"
        return None, None

    async def _gestdown_show_id(self, title: str, tmdb_id: int) -> str | None:
        response = await self._client.get(f"https://api.gestdown.info/shows/search/{quote(title)}")
        if response.status_code == 404:
            return None
        response.raise_for_status()
        shows = response.json().get("shows") or []
        for show in shows:
            if show.get("tmdbId") == tmdb_id:
                return show.get("id")
        return None

    def _release_name(self, item: dict[str, Any], name_keys: tuple[str, ...]) -> str:
        for key in name_keys:
            value = item.get(key)
            if value:
                return str(value)
        attributes = item.get("attributes") or {}
        for key in ("release", "feature_details"):
            value = attributes.get(key)
            if isinstance(value, dict):
                value = value.get("title") or value.get("movie_name")
            if value:
                return str(value)
        return ""

    def _pick_item(
        self,
        items: list[dict[str, Any]],
        *,
        title: str,
        english_title: str | None,
        year: int | None,
        runtime: int | None,
        name_keys: tuple[str, ...] = ("release_name", "release", "name", "filename"),
    ) -> dict[str, Any] | None:
        matched = []
        for item in items:
            release_name = self._release_name(item, name_keys)
            if not release_matches_title(
                release_name,
                title=title,
                english_title=english_title,
                year=year,
            ):
                continue
            matched.append(item)
        if not matched:
            return None
        expected = (runtime or 0) * 60

        def rank(item: dict[str, Any]) -> tuple[Any, ...]:
            duration = item.get("duration_s") or item.get("duration") or 0
            duration_gap = abs(int(duration) - expected) if expected and duration else 10**9
            release_name = self._release_name(item, name_keys)
            year_hit = 0 if year and year in release_years(release_name) else 1
            return (
                year_hit,
                duration_gap,
                0 if str(item.get("encoding") or "").lower().startswith("utf") else 1,
                1 if item.get("hearing_impaired") else 0,
                1 if item.get("ai_transcribed") else 0,
            )

        return sorted(matched, key=rank)[0]

    def _pick_option(self, items: list[dict[str, Any]], *, year: int | None, runtime: int | None) -> dict[str, Any]:
        expected = (runtime or 0) * 60

        def rank(item: dict[str, Any]) -> tuple[Any, ...]:
            duration = item.get("duration_s") or 0
            duration_gap = abs(int(duration) - expected) if expected and duration else 10**9
            year_hit = 0 if year and year in release_years(item.get("release_name")) else 1
            return (
                year_hit,
                duration_gap,
                0 if str(item.get("encoding") or "").lower().startswith("utf") else 1,
                1 if item.get("hearing_impaired") else 0,
            )

        return sorted(items, key=rank)[0]

    def _option(
        self,
        *,
        provider: str,
        subtitle_id: str,
        release_name: str | None,
        download_url: str | None,
        encoding: str | None = None,
        duration_s: int | None = None,
        hearing_impaired: bool = False,
    ) -> dict[str, Any] | None:
        if not subtitle_id or not download_url:
            return None
        return {
            "id": f"{provider}:{subtitle_id}",
            "provider": provider,
            "subtitle_id": str(subtitle_id),
            "release_name": release_name or f"{provider} {subtitle_id}",
            "download_url": download_url,
            "encoding": encoding,
            "duration_s": duration_s,
            "hearing_impaired": hearing_impaired,
        }

    async def _download_choice(self, choice: dict[str, Any]) -> tuple[bytes, str | None]:
        provider = choice.get("provider")
        if provider == "opensubtitles":
            headers = {
                "Api-Key": self.settings.opensubtitles_api_key,
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "Content-Type": "application/json",
            }
            download = await self._client.post(
                "https://api.opensubtitles.com/api/v1/download",
                headers=headers,
                json={"file_id": int(choice["subtitle_id"]), "sub_format": "srt"},
            )
            download.raise_for_status()
            link = download.json().get("link")
            if not link:
                raise RuntimeError("Subtitle download failed")
            file_response = await self._client.get(link)
            file_response.raise_for_status()
            return file_response.content, "utf-8"
        url = choice.get("download_url") or ""
        if not url:
            raise RuntimeError("Subtitle download failed")
        response = await self._client.get(url)
        response.raise_for_status()
        return response.content, choice.get("encoding")

    async def _list_subtitledb(self, **kwargs: Any) -> list[dict[str, Any]]:
        media_type = kwargs["media_type"]
        language = kwargs["language"]
        if media_type == "tv" and kwargs["season"] and kwargs["episode"]:
            url = (
                f"https://api.thesubtitledb.org/v1/by-tmdb/tv/{kwargs['tmdb_id']}"
                f"/season/{kwargs['season']}/episode/{kwargs['episode']}"
            )
        elif kwargs.get("imdb_id"):
            url = f"https://api.thesubtitledb.org/v1/by-imdb/{kwargs['imdb_id']}"
        else:
            url = f"https://api.thesubtitledb.org/v1/by-tmdb/{media_type}/{kwargs['tmdb_id']}"
        response = await self._client.get(url, params={"lang": language, "format": "srt", "limit": 30})
        if response.status_code == 404:
            return []
        response.raise_for_status()
        items = ((response.json().get("subtitles") or {}).get("items")) or []
        options = []
        for item in items:
            option = self._option(
                provider="subtitledb",
                subtitle_id=str(item.get("id") or ""),
                release_name=item.get("release_name"),
                download_url=item.get("download_url"),
                encoding=item.get("encoding"),
                duration_s=item.get("duration_s"),
                hearing_impaired=bool(item.get("hearing_impaired")),
            )
            if option:
                options.append(option)
        return options

    async def _list_opensubtitles(self, **kwargs: Any) -> list[dict[str, Any]]:
        if not self.settings.opensubtitles_api_key:
            return []
        params: dict[str, Any] = {"languages": kwargs["language"]}
        if kwargs["media_type"] == "tv":
            params.update(
                {
                    "parent_tmdb_id": kwargs["tmdb_id"],
                    "season_number": kwargs["season"],
                    "episode_number": kwargs["episode"],
                    "type": "episode",
                }
            )
        else:
            params.update({"tmdb_id": kwargs["tmdb_id"], "type": "movie"})
        headers = {
            "Api-Key": self.settings.opensubtitles_api_key,
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        response = await self._client.get(
            "https://api.opensubtitles.com/api/v1/subtitles",
            params=params,
            headers=headers,
        )
        response.raise_for_status()
        options = []
        for item in response.json().get("data") or []:
            attributes = item.get("attributes") or {}
            files = attributes.get("files") or []
            if not files:
                continue
            option = self._option(
                provider="opensubtitles",
                subtitle_id=str(files[0].get("file_id") or ""),
                release_name=attributes.get("release") or files[0].get("file_name"),
                download_url=f"opensubtitles:{files[0].get('file_id')}",
                encoding="utf-8",
                hearing_impaired=bool(attributes.get("hearing_impaired")),
            )
            if option:
                options.append(option)
        return options

    async def _list_subdl(self, **kwargs: Any) -> list[dict[str, Any]]:
        if not self.settings.subdl_api_key:
            return []
        params: dict[str, Any] = {
            "api_key": self.settings.subdl_api_key,
            "tmdb_id": kwargs["tmdb_id"],
            "type": kwargs["media_type"],
            "languages": kwargs["language"].upper(),
            "subs_per_page": 20,
        }
        if kwargs["media_type"] == "tv":
            params["season_number"] = kwargs["season"]
            params["episode_number"] = kwargs["episode"]
        response = await self._client.get("https://api.subdl.com/api/v1/subtitles", params=params)
        response.raise_for_status()
        options = []
        for index, item in enumerate(response.json().get("subtitles") or []):
            url = item.get("url") or ""
            if url.startswith("/"):
                url = "https://dl.subdl.com" + url
            option = self._option(
                provider="subdl",
                subtitle_id=str(item.get("id") or item.get("name") or index),
                release_name=item.get("release_name") or item.get("name"),
                download_url=url,
            )
            if option:
                options.append(option)
        return options

    async def _list_wyzie(self, **kwargs: Any) -> list[dict[str, Any]]:
        if not self.settings.wyzie_api_key:
            return []
        params: dict[str, Any] = {
            "id": kwargs["tmdb_id"],
            "language": kwargs["language"],
            "format": "srt",
            "key": self.settings.wyzie_api_key,
        }
        if kwargs["media_type"] == "tv":
            params["season"] = kwargs["season"]
            params["episode"] = kwargs["episode"]
        response = await self._client.get("https://sub.wyzie.io/search", params=params)
        response.raise_for_status()
        items = response.json() if isinstance(response.json(), list) else []
        options = []
        for index, item in enumerate(items):
            option = self._option(
                provider="wyzie",
                subtitle_id=str(item.get("id") or index),
                release_name=item.get("release") or item.get("filename"),
                download_url=item.get("url"),
                encoding=item.get("encoding"),
            )
            if option:
                options.append(option)
        return options

    async def _list_mysubs(self, **kwargs: Any) -> list[dict[str, Any]]:
        ident = kwargs.get("imdb_id") or kwargs["tmdb_id"]
        params: dict[str, Any] = {"lang": kwargs["language"]}
        if kwargs["media_type"] == "tv":
            params["season"] = kwargs["season"]
            params["episode"] = kwargs["episode"]
        response = await self._client.get(
            f"https://www.mysubs.org/api/v1/titles/{ident}/subtitles",
            params=params,
        )
        if response.status_code == 404:
            return []
        response.raise_for_status()
        options = []
        for index, item in enumerate(response.json().get("data") or []):
            url = ((item.get("urls") or {}).get("vtt")) or ((item.get("urls") or {}).get("srt"))
            option = self._option(
                provider="mysubs",
                subtitle_id=str(item.get("id") or index),
                release_name=item.get("release") or item.get("title") or item.get("name"),
                download_url=url,
                encoding="utf-8",
            )
            if option:
                options.append(option)
        return options

    async def _list_gestdown(self, **kwargs: Any) -> list[dict[str, Any]]:
        if kwargs["media_type"] != "tv" or not kwargs["season"] or not kwargs["episode"]:
            return []
        show_id = await self._gestdown_show_id(kwargs.get("english_title") or kwargs["title"], kwargs["tmdb_id"])
        if not show_id:
            return []
        options = []
        for language_name in LANGUAGE_NAMES.get(kwargs["language"], [kwargs["language"]]):
            response = await self._client.get(
                "https://api.gestdown.info/subtitles/get/"
                f"{show_id}/{kwargs['season']}/{kwargs['episode']}/{quote(language_name)}"
            )
            if response.status_code in {404, 423}:
                continue
            response.raise_for_status()
            for item in response.json().get("matchingSubtitles") or []:
                if not item.get("completed"):
                    continue
                download_uri = item.get("downloadUri") or ""
                url = download_uri if download_uri.startswith("http") else f"https://api.gestdown.info{download_uri}"
                option = self._option(
                    provider="gestdown",
                    subtitle_id=str(item.get("id") or download_uri),
                    release_name=item.get("version") or item.get("downloadUri"),
                    download_url=url,
                    encoding="utf-8",
                )
                if option:
                    options.append(option)
            if options:
                break
        return options
