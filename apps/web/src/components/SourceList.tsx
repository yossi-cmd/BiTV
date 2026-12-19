"use client";

import Link from "next/link";
import type { PlaybackPlan, SourceGroup, SourceHit, WatchContext } from "@/lib/types";
import { playHref, qualityLabel } from "@/lib/playback";

function playableSources(sources: SourceHit[], groups?: SourceGroup[]) {
  if (groups?.length) {
    return groups.flatMap((group) => group.qualities.flatMap((quality) => quality.sources));
  }
  return sources;
}

export function SourceList({
  sources,
  groups,
  playback,
  loading,
  error,
  emptyLabel = "אין מקור זמין כרגע.",
  watchContext,
}: {
  sources: SourceHit[];
  groups?: SourceGroup[];
  playback?: PlaybackPlan;
  loading?: boolean;
  error?: string | null;
  emptyLabel?: string;
  watchContext?: WatchContext;
}) {
  if (loading) {
    return (
      <div className="flex gap-3">
        {Array.from({ length: 2 }).map((_, index) => (
          <div key={index} className="skeleton h-11 w-24 rounded-sm" />
        ))}
      </div>
    );
  }
  if (error) {
    return <p className="text-sm text-[#f0c9c9]">{error}</p>;
  }

  if (playback?.bound && playback.parts.length && watchContext) {
    return (
      <div className="space-y-2">
        <Link
          href={playHref({
            mediaType: watchContext.mediaType,
            tmdbId: watchContext.tmdbId,
            season: watchContext.season || playback.parts[0]?.season || 0,
            episode: watchContext.episode || playback.parts[0]?.episode || 0,
          })}
          autoFocus
          className="inline-flex rounded-sm px-5 py-2.5 text-sm font-semibold btn-primary hover:bg-white/80"
        >
          נגן
        </Link>
        <p className="text-sm text-[#b3b3b3]">
          {playback.parts.length > 1 ? `${playback.parts.length} חלקים ינוגנו כסרט אחד.` : "מנגן את המקור שנבחר בהגדרות."}
        </p>
      </div>
    );
  }

  const items = playableSources(sources, groups);
  if (!items.length) {
    return <p className="text-sm text-[#b3b3b3]">{emptyLabel}</p>;
  }

  const uniqueQualities = new Map<string, SourceHit>();
  for (const source of items) {
    const quality = (source.quality || "unknown").toLowerCase();
    const current = uniqueQualities.get(quality);
    if (!current || (source.size_bytes || 0) > (current.size_bytes || 0)) {
      uniqueQualities.set(quality, source);
    }
  }

  const entries = [...uniqueQualities.entries()];
  return (
    <div className="flex flex-wrap gap-3">
      {entries.map(([quality, source], index) => (
        <Link
          key={`${source.source_key}-${source.message_id}`}
          href={
            watchContext
              ? playHref({
                  mediaType: watchContext.mediaType,
                  tmdbId: watchContext.tmdbId,
                  season: source.season ?? (watchContext.mediaType === "movie" ? 0 : undefined),
                  episode: source.episode ?? (watchContext.mediaType === "movie" ? 0 : undefined),
                  quality,
                })
              : `/watch/${source.source_key}/${source.message_id}`
          }
          autoFocus={index === 0}
          className={`rounded-sm px-5 py-2.5 text-sm font-semibold ${
            index === 0 ? "btn-primary hover:bg-white/80" : "btn-secondary hover:bg-white/30"
          }`}
        >
          {entries.length === 1 ? "נגן" : qualityLabel(quality)}
        </Link>
      ))}
    </div>
  );
}
