import type { PlaybackPlan, SourceHit, SourcesResponse, WatchContext } from "./types";

export function qualityLabel(quality: string) {
  if (quality === "sd") return "רגיל";
  if (quality === "unknown") return "נגן";
  return quality.toUpperCase();
}

export function playHref(context: WatchContext & { season?: number; episode?: number; startAt?: number; quality?: string }) {
  const params = new URLSearchParams({
    mediaType: context.mediaType,
    tmdbId: String(context.tmdbId),
    season: String(context.season || 0),
    episode: String(context.episode || 0),
  });
  if (context.startAt && context.startAt > 5) params.set("t", String(Math.floor(context.startAt)));
  if (context.quality) params.set("quality", context.quality);
  return `/play?${params}`;
}

export function playbackParts(payload: SourcesResponse, quality?: string | null): SourceHit[] {
  if (payload.playback?.bound && payload.playback.parts.length) {
    return payload.playback.parts;
  }
  if (quality) {
    const match = payload.sources.find((item) => (item.quality || "unknown").toLowerCase() === quality);
    if (match) return [match];
  }
  if (payload.playback?.parts.length) return payload.playback.parts;
  return payload.sources[0] ? [payload.sources[0]] : [];
}

export function sourceLabel(source: SourceHit) {
  return source.file_name || source.caption || `${source.source_title} · ${source.message_id}`;
}

export function planLabel(plan?: PlaybackPlan | null) {
  if (!plan?.parts.length) return null;
  if (plan.parts.length === 1) return sourceLabel(plan.parts[0]);
  return `${plan.parts.length} חלקים`;
}
