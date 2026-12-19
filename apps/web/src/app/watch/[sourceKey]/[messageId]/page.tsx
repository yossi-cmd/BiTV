"use client";

import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { VideoPlayer } from "@/components/VideoPlayer";
import { api, apiUrl } from "@/lib/api";
import type { MediaType } from "@/lib/types";

function WatchPlayer() {
  const params = useParams<{ sourceKey: string; messageId: string }>();
  const router = useRouter();
  const searchParams = useSearchParams();
  const src = apiUrl(`/api/playback/${params.sourceKey}/${params.messageId}`);
  const mediaType = searchParams.get("mediaType") as MediaType | null;
  const tmdbId = Number(searchParams.get("tmdbId") || 0);
  const season = Number(searchParams.get("season") || 0);
  const episode = Number(searchParams.get("episode") || 0);
  const startAt = Number(searchParams.get("t") || 0);
  const backHref =
    mediaType === "tv" && tmdbId
      ? `/tv/${tmdbId}`
      : mediaType === "movie" && tmdbId
        ? `/movie/${tmdbId}`
        : "/";

  async function playFollowing() {
    if (mediaType !== "tv" || !tmdbId || !season || !episode) return;
    try {
      const next = await api.followingEpisode(String(tmdbId), season, episode);
      if (next.series_completed || (next.season === season && next.episode === episode)) return;
      router.push(
        `/play?mediaType=tv&tmdbId=${tmdbId}&season=${next.season}&episode=${next.episode}`,
      );
    } catch {
      // Stay on the finished episode if the next one cannot be loaded.
    }
  }

  return (
    <VideoPlayer
      src={src}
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

export default function WatchPage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-black" />}>
      <WatchPlayer />
    </Suspense>
  );
}
