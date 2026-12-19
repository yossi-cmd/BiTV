from __future__ import annotations

import re
from dataclasses import dataclass

YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
SEASON_EPISODE_RE = re.compile(
    r"(?:s|season|עונה)\s*0*(\d{1,2})\s*(?:e|x|episode|פרק)\s*0*(\d{1,3})",
    re.IGNORECASE,
)
EPISODE_ONLY_RE = re.compile(
    r"(?:e|episode|פרק)\s*0*(\d{1,3})",
    re.IGNORECASE,
)
QUALITY_RE = re.compile(
    r"\b(2160p|1080p|720p|480p|bluray|webrip|web-dl|hdrip|x264|x265|hevc)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedMediaHint:
    title_guess: str
    year: int | None
    season: int | None
    episode: int | None
    quality: str | None


def parse_media_text(*parts: str | None) -> ParsedMediaHint:
    text = " ".join(part for part in parts if part).strip()
    year_match = YEAR_RE.search(text)
    season_match = SEASON_EPISODE_RE.search(text)
    episode_match = None if season_match else EPISODE_ONLY_RE.search(text)
    quality_match = QUALITY_RE.search(text)

    cleaned = QUALITY_RE.sub(" ", text)
    cleaned = SEASON_EPISODE_RE.sub(" ", cleaned)
    cleaned = YEAR_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[._\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -_.")

    return ParsedMediaHint(
        title_guess=cleaned or text,
        year=int(year_match.group(1)) if year_match else None,
        season=int(season_match.group(1)) if season_match else None,
        episode=(
            int(season_match.group(2))
            if season_match
            else int(episode_match.group(1))
            if episode_match
            else None
        ),
        quality=quality_match.group(1).lower() if quality_match else None,
    )
