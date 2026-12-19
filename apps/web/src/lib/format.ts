import type { MediaType, TitleCard } from "./types";

export function titleHref(item: Pick<TitleCard, "media_type" | "tmdb_id">) {
  return item.media_type === "tv" ? `/tv/${item.tmdb_id}` : `/movie/${item.tmdb_id}`;
}

export function mediaLabel(mediaType: MediaType) {
  return mediaType === "tv" ? "סדרה" : "סרט";
}

export function formatBytes(size?: number | null) {
  if (!size) return "גודל לא ידוע";
  const units = ["B", "KB", "MB", "GB"];
  let value = size;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function formatRuntime(minutes?: number | null) {
  if (!minutes) return null;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} דק׳`;
  return `${hours} שע׳ ${rest} דק׳`;
}
