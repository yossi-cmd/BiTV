from __future__ import annotations

import re
from dataclasses import dataclass

YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
SEASON_EPISODE_RE = re.compile(
    r"(?:s|season|עונה)\s*0*(\d{1,2})\s*(?:e|x|episode|פרק)\s*0*(\d{1,3})",
    re.IGNORECASE,
)
# ע33פ2, ע33_פ2, and ע33_2027פ2: a year or other separator may sit between the season and the episode.
HEBREW_SHORT_SE_RE = re.compile(
    r"ע\s*0*(\d{1,2})(?:[\s._\-]*(?:19|20)\d{2})?[\s._\-]*פ\s*0*(\d{1,3})(?!\d)"
)
BARE_SE_RE = re.compile(r"(?<!\d)(\d{1,2})\s*[-xX]\s*(\d{1,3})(?!\d)")
SEASON_ONLY_RE = re.compile(r"(?:season|עונה)\s*0*(\d{1,2})", re.IGNORECASE)
EPISODE_ONLY_RE = re.compile(r"(?:e|episode|פרק)\s*0*(\d{1,3})", re.IGNORECASE)
BIDI_RE = re.compile(r"[\u200e\u200f\u202a-\u202e]")
QUALITY_RE = re.compile(
    r"(?<![A-Za-z0-9])(2160p|1080p|720p|480p|bluray|webrip|web-dl|hdrip|x264|x265|hevc)(?![A-Za-z0-9])",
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
    text = clean_title(" ".join(part for part in parts if part).strip())
    # Filenames join words with underscores. Season markers are matched after those become spaces.
    match_text = re.sub(r"_+", " ", text)
    season_episode = (
        SEASON_EPISODE_RE.search(match_text)
        or HEBREW_SHORT_SE_RE.search(match_text)
        or BARE_SE_RE.search(match_text)
    )
    season_only = None if season_episode else SEASON_ONLY_RE.search(match_text)
    episode_only = None if season_episode else EPISODE_ONLY_RE.search(match_text)
    year_source = match_text
    if season_episode:
        year_source = match_text[: season_episode.start()] + " " + match_text[season_episode.end() :]
    year_match = YEAR_RE.search(year_source)
    quality_match = QUALITY_RE.search(match_text)
    cleaned = QUALITY_RE.sub(" ", match_text)
    cleaned = SEASON_EPISODE_RE.sub(" ", cleaned)
    cleaned = HEBREW_SHORT_SE_RE.sub(" ", cleaned)
    cleaned = BARE_SE_RE.sub(" ", cleaned)
    cleaned = YEAR_RE.sub(" ", cleaned)
    cleaned = re.sub(r"[._\-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -_.")
    return ParsedMediaHint(
        title_guess=cleaned or text,
        year=int(year_match.group(1)) if year_match else None,
        season=(
            int(season_episode.group(1))
            if season_episode
            else int(season_only.group(1))
            if season_only
            else None
        ),
        episode=(
            int(season_episode.group(2))
            if season_episode
            else int(episode_only.group(1))
            if episode_only
            else None
        ),
        quality=quality_match.group(1).lower() if quality_match else None,
    )


def clean_title(value: str) -> str:
    return BIDI_RE.sub("", value or "").strip()


def normalize_text(value: str) -> str:
    value = clean_title(value).lower()
    value = re.sub(r"[_\-./\\]+", " ", value)
    value = re.sub(r"[^\w\s]+", " ", value, flags=re.UNICODE)
    return re.sub(r"\s+", " ", value).strip()
