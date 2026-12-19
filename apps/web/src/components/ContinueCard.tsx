"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { PosterCard } from "@/components/PosterCard";
import { api } from "@/lib/api";
import { playHref, playbackParts } from "@/lib/playback";
import type { ContinueItem } from "@/lib/types";

export function ContinueCard({ item }: { item: ContinueItem }) {
  const router = useRouter();
  const [loading, setLoading] = useState(false);

  async function play() {
    if (loading) return;
    setLoading(true);
    try {
      const payload =
        item.media_type === "tv"
          ? await api.sources("tv", String(item.tmdb_id), item.season, item.episode)
          : await api.sources("movie", String(item.tmdb_id));
      const parts = playbackParts(payload);
      if (!parts.length) {
        router.push(item.media_type === "tv" ? `/tv/${item.tmdb_id}` : `/movie/${item.tmdb_id}`);
        return;
      }
      router.push(
        playHref({
          mediaType: item.media_type,
          tmdbId: item.tmdb_id,
          season: item.season || 0,
          episode: item.episode || 0,
          startAt: item.position_seconds,
        }),
      );
    } catch {
      router.push(item.media_type === "tv" ? `/tv/${item.tmdb_id}` : `/movie/${item.tmdb_id}`);
    } finally {
      setLoading(false);
    }
  }

  return (
    <button type="button" onClick={() => void play()} className="relative shrink-0 text-start" disabled={loading}>
      <PosterCard item={item} href={null} />
      {loading ? (
        <span className="absolute inset-0 flex items-center justify-center rounded-sm bg-black/55 text-xs text-white">
          טוען...
        </span>
      ) : null}
    </button>
  );
}
