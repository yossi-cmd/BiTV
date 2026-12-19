export const SUBTITLE_LANGUAGES = [
  { code: "he", label: "עברית" },
  { code: "en", label: "אנגלית" },
  { code: "ar", label: "ערבית" },
  { code: "ru", label: "רוסית" },
  { code: "es", label: "ספרדית" },
  { code: "fr", label: "צרפתית" },
] as const;

export type SubtitleLanguage = (typeof SUBTITLE_LANGUAGES)[number]["code"];

export const SUBTITLE_SIZES = [
  { id: "sm", label: "קטן", value: 0.9 },
  { id: "md", label: "בינוני", value: 1.15 },
  { id: "lg", label: "גדול", value: 1.5 },
  { id: "xl", label: "ענק", value: 1.9 },
] as const;

export type SubtitleSize = (typeof SUBTITLE_SIZES)[number]["id"];

const LANGUAGE_KEY = "bitv.subtitleLanguage";
const ENABLED_KEY = "bitv.subtitlesEnabled";
const SIZE_KEY = "bitv.subtitleSize";

function titleKey(mediaType: string, tmdbId: number) {
  return `bitv.subtitlePref.${mediaType}.${tmdbId}`;
}

function episodeKey(mediaType: string, tmdbId: number, season: number, episode: number) {
  return `bitv.subtitlePref.${mediaType}.${tmdbId}.${season}.${episode}`;
}

function titleOffsetKey(mediaType: string, tmdbId: number) {
  return `bitv.subtitleOffset.${mediaType}.${tmdbId}`;
}

function seasonOffsetKey(tmdbId: number, season: number) {
  return `bitv.subtitleOffset.tv.${tmdbId}.s${season}`;
}

function episodeOffsetKey(mediaType: string, tmdbId: number, season: number, episode: number) {
  return `bitv.subtitleOffset.${mediaType}.${tmdbId}.${season}.${episode}`;
}

function readOffset(key: string) {
  const raw = window.localStorage.getItem(key);
  if (raw == null || raw === "") return null;
  const value = Number(raw);
  return Number.isFinite(value) ? value : null;
}

function emitChange() {
  window.dispatchEvent(new Event("bitv-subtitles"));
}

export function getSubtitleLanguage(): SubtitleLanguage {
  if (typeof window === "undefined") return "he";
  const value = window.localStorage.getItem(LANGUAGE_KEY);
  return SUBTITLE_LANGUAGES.some((item) => item.code === value) ? (value as SubtitleLanguage) : "he";
}

export function setSubtitleLanguage(language: SubtitleLanguage) {
  window.localStorage.setItem(LANGUAGE_KEY, language);
  emitChange();
}

export function getGlobalSubtitlesEnabled() {
  if (typeof window === "undefined") return true;
  return window.localStorage.getItem(ENABLED_KEY) !== "off";
}

export function setGlobalSubtitlesEnabled(enabled: boolean) {
  window.localStorage.setItem(ENABLED_KEY, enabled ? "on" : "off");
  emitChange();
}

export function getTitleSubtitlesEnabled(mediaType: string, tmdbId: number) {
  if (typeof window === "undefined") return getGlobalSubtitlesEnabled();
  const value = window.localStorage.getItem(titleKey(mediaType, tmdbId));
  if (value === "on" || value === "off") return value === "on";
  return getGlobalSubtitlesEnabled();
}

export function setTitleSubtitlesEnabled(mediaType: string, tmdbId: number, enabled: boolean) {
  window.localStorage.setItem(titleKey(mediaType, tmdbId), enabled ? "on" : "off");
  emitChange();
}

export function getEpisodeSubtitlesEnabled(
  mediaType: string,
  tmdbId: number,
  season: number,
  episode: number,
) {
  if (typeof window === "undefined") return getTitleSubtitlesEnabled(mediaType, tmdbId);
  const value = window.localStorage.getItem(episodeKey(mediaType, tmdbId, season, episode));
  if (value === "on" || value === "off") return value === "on";
  return getTitleSubtitlesEnabled(mediaType, tmdbId);
}

export function setEpisodeSubtitlesEnabled(
  mediaType: string,
  tmdbId: number,
  season: number,
  episode: number,
  enabled: boolean,
) {
  window.localStorage.setItem(episodeKey(mediaType, tmdbId, season, episode), enabled ? "on" : "off");
  emitChange();
}

export function getSubtitleSize(): SubtitleSize {
  if (typeof window === "undefined") return "md";
  const value = window.localStorage.getItem(SIZE_KEY);
  return SUBTITLE_SIZES.some((item) => item.id === value) ? (value as SubtitleSize) : "md";
}

export function setSubtitleSize(size: SubtitleSize) {
  window.localStorage.setItem(SIZE_KEY, size);
  emitChange();
}

export function subtitleSizeValue(size: SubtitleSize = getSubtitleSize()) {
  return SUBTITLE_SIZES.find((item) => item.id === size)?.value ?? 1.15;
}

export function getTitleSubtitleOffset(mediaType: string, tmdbId: number) {
  if (typeof window === "undefined") return 0;
  return readOffset(titleOffsetKey(mediaType, tmdbId)) ?? 0;
}

export function setTitleSubtitleOffset(mediaType: string, tmdbId: number, offset: number) {
  const next = Math.round(offset * 10) / 10;
  window.localStorage.setItem(titleOffsetKey(mediaType, tmdbId), String(next));
  emitChange();
  return next;
}

export function getSeasonSubtitleOffset(tmdbId: number, season: number) {
  if (typeof window === "undefined") return getTitleSubtitleOffset("tv", tmdbId);
  return readOffset(seasonOffsetKey(tmdbId, season)) ?? getTitleSubtitleOffset("tv", tmdbId);
}

export function setSeasonSubtitleOffset(tmdbId: number, season: number, offset: number) {
  const next = Math.round(offset * 10) / 10;
  window.localStorage.setItem(seasonOffsetKey(tmdbId, season), String(next));
  emitChange();
  return next;
}

export function getSubtitleOffset(
  mediaType: string,
  tmdbId: number,
  season: number,
  episode: number,
) {
  if (typeof window === "undefined") return 0;
  if (mediaType === "movie") {
    return readOffset(episodeOffsetKey(mediaType, tmdbId, season, episode)) ?? getTitleSubtitleOffset(mediaType, tmdbId);
  }
  return (
    readOffset(episodeOffsetKey(mediaType, tmdbId, season, episode)) ??
    (season ? getSeasonSubtitleOffset(tmdbId, season) : getTitleSubtitleOffset(mediaType, tmdbId))
  );
}

export function setSubtitleOffset(
  mediaType: string,
  tmdbId: number,
  season: number,
  episode: number,
  offset: number,
) {
  const next = Math.round(offset * 10) / 10;
  window.localStorage.setItem(episodeOffsetKey(mediaType, tmdbId, season, episode), String(next));
  emitChange();
  return next;
}

export function languageLabel(code: string) {
  return SUBTITLE_LANGUAGES.find((item) => item.code === code)?.label || code;
}

export function formatOffset(offset: number) {
  if (!offset) return "0.0 שנ׳";
  return `${offset > 0 ? "+" : ""}${offset.toFixed(1)} שנ׳`;
}

export type ParsedCue = {
  start: number;
  end: number;
  text: string;
};

function parseTimestamp(value: string) {
  const parts = value.trim().replace(",", ".").split(":");
  if (parts.length === 3) {
    return Number(parts[0]) * 3600 + Number(parts[1]) * 60 + Number(parts[2]);
  }
  if (parts.length === 2) {
    return Number(parts[0]) * 60 + Number(parts[1]);
  }
  return Number(value);
}

const RTL_CHARS = /[\u0590-\u05FF\u0600-\u06FF]/;
const BIDI_MARKS = /[\u200E\u200F\u202A-\u202E\u2066-\u2069]/g;
const LEADING_PUNCT = /^(?:\.{3}|[.?!,;:…]+)/;
const TRAILING_DIALOGUE_DASH = /-$/;

function stripBidi(text: string) {
  return text.replace(BIDI_MARKS, "");
}

function unwrapTags(line: string) {
  const open = line.match(/^((?:<\/?[^>]+>)+)/)?.[1] || "";
  const close = line.match(/((?:<\/?[^>]+>)+)$/)?.[1] || "";
  const inner = line.slice(open.length, line.length - close.length);
  return { open, inner, close };
}

function looksVisualHebrew(line: string) {
  const plain = stripBidi(line).replace(/<\/?[^>]+>/g, "").trim();
  if (!RTL_CHARS.test(plain)) return false;
  return LEADING_PUNCT.test(plain) || TRAILING_DIALOGUE_DASH.test(plain);
}

function visualLineToLogical(line: string) {
  const { open, inner, close } = unwrapTags(stripBidi(line).trim());
  let text = inner.trim();
  let leading = "";
  const punct = text.match(LEADING_PUNCT)?.[0];
  if (punct) {
    leading = punct;
    text = text.slice(punct.length).trimStart();
  }
  let dash = "";
  if (TRAILING_DIALOGUE_DASH.test(text)) {
    dash = "-";
    text = text.slice(0, -1).trimEnd();
  }
  return `${open}${dash}${text}${leading}${close}`;
}

export function normalizeCueText(text: string, language = "he") {
  const lines = text.split("\n");
  const rtl = language === "he" || language === "ar" || lines.some((line) => RTL_CHARS.test(line));
  if (!rtl) return text;
  const visual = lines.some(looksVisualHebrew);
  const normalized = lines.map((line) => (visual ? visualLineToLogical(line) : stripBidi(line)));
  return normalized.map((line) => `\u2067${line}\u2069`).join("\n");
}

export function parseVtt(source: string, language = "he"): ParsedCue[] {
  const blocks = source.replace(/\r/g, "").split(/\n\n+/);
  const cues: ParsedCue[] = [];
  for (const block of blocks) {
    const lines = block.split("\n").filter((line) => line.trim() && line.trim() !== "WEBVTT");
    const timingIndex = lines.findIndex((line) => line.includes("-->"));
    if (timingIndex < 0) continue;
    const [startRaw, endRaw] = lines[timingIndex].split("-->");
    const start = parseTimestamp(startRaw);
    const end = parseTimestamp((endRaw || "").trim().split(" ")[0] || "");
    const text = lines.slice(timingIndex + 1).join("\n").trim();
    if (!text || !Number.isFinite(start) || !Number.isFinite(end)) continue;
    cues.push({ start, end, text: normalizeCueText(text, language) });
  }
  return cues;
}
