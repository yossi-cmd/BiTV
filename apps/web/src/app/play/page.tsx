"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { VideoPlayer } from "@/components/VideoPlayer";
import { api, apiUrl } from "@/lib/api";
import { playHref, playbackParts } from "@/lib/playback";
import type { MediaType, SourceHit } from "@/lib/types";

function PlaySession() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const mediaType = (searchParams.get("mediaType") as MediaType | null) || "movie";
  const tmdbId = Number(searchParams.get("tmdbId") || 0);
  const season = Number(searchParams.get("season") || 0);
  const episode = Number(searchParams.get("episode") || 0);
  const startAt = Number(searchParams.get("t") || 0);
  const quality = searchParams.get("quality");
  const [parts, setParts] = useState<SourceHit[]>([]);
  const [error, setError] = useState<string | null>(null);
  const backHref =
    mediaType === "tv" && tmdbId ? `/tv/${tmdbId}` : mediaType === "movie" && tmdbId ? `/movie/${tmdbId}` : "/";

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const payload =
          mediaType === "tv"
            ? await api.sources("tv", String(tmdbId), season, episode)
            : await api.sources("movie", String(tmdbId));
        if (cancelled) return;
        const nextParts = playbackParts(payload, quality);
        if (!nextParts.length) {
          setError("לא נמצא מקור לניגון.");
          return;
        }
        setParts(nextParts);
      } catch {
        if (!cancelled) setError("לא הצלחנו לטעון את המקור.");
      }
    }
    if (tmdbId) void load();
    return () => {
      cancelled = true;
    };
  }, [mediaType, tmdbId, season, episode, quality]);

  async function playFollowing() {
    if (mediaType !== "tv" || !tmdbId || !season || !episode) return;
    try {
      const next = await api.followingEpisode(String(tmdbId), season, episode);
      if (next.series_completed || (next.season === season && next.episode === episode)) return;
      router.push(
        playHref({
          mediaType: "tv",
          tmdbId,
          season: next.season,
          episode: next.episode,
        }),
      );
    } catch {
      // Stay on the finished episode if the next one cannot be loaded.
    }
  }

  if (error) {
    return <p className="px-6 py-28 text-center text-[#f0c9c9]">{error}</p>;
  }
  if (!parts.length) {
    return <div className="min-h-screen bg-black" />;
  }

  return (
    <VideoPlayer
      parts={parts.map((part) => apiUrl(part.playback_path))}
      backHref={backHref}
      mediaType={mediaType}
      tmdbId={tmdbId}
      season={season}
      episode={episode}
      startAt={startAt}
      onEnded={() => {
        void playFollowing();
      }}
    />
  );
}

export default function PlayPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-black" />}>
      <PlaySession />
    </Suspense>
  );
}
