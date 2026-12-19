"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { TitleSkeleton } from "@/components/Skeletons";
import { SourceSettings } from "@/components/SourceSettings";
import { SubtitleSettings } from "@/components/SubtitleSettings";
import { TitleSettings } from "@/components/TitleSettings";
import { api } from "@/lib/api";
import { playHref, qualityLabel } from "@/lib/playback";
import type { Episode, PlaybackBinding, SourceGroup, TitleDetails } from "@/lib/types";

export default function SeasonPage() {
  const params = useParams<{ id: string; season: string }>();
  const [show, setShow] = useState<TitleDetails | null>(null);
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [seasonPoster, setSeasonPoster] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [groups, setGroups] = useState<SourceGroup[]>([]);
  const [bindings, setBindings] = useState<PlaybackBinding[]>([]);
  const [openEpisode, setOpenEpisode] = useState<number | null>(null);
  const [sourcesLoading, setSourcesLoading] = useState(true);
  const [sourcesError, setSourcesError] = useState<string | null>(null);

  useEffect(() => {
    setShow(null);
    setError(null);
    setGroups([]);
    setBindings([]);
    setOpenEpisode(null);
    setSeasonPoster(null);
    setSourcesError(null);
    setSourcesLoading(true);
    api
      .season(params.id, params.season)
      .then((payload) => {
        setShow(payload.show);
        setEpisodes(payload.season.payload.episodes || []);
        setSeasonPoster(payload.season.poster_url || payload.show.backdrop_url || null);
      })
      .catch(() => setError("לא הצלחנו לטעון את העונה."));
  }, [params.id, params.season]);

  useEffect(() => {
    let cancelled = false;
    setSourcesLoading(true);
    setSourcesError(null);
    Promise.all([
      api.sources("tv", params.id, Number(params.season)),
      api.seasonBindings(params.id, Number(params.season)),
    ])
      .then(([payload, bindingPayload]) => {
        if (cancelled) return;
        setGroups(payload.groups || []);
        setBindings(bindingPayload.items || []);
      })
      .catch(() => {
        if (!cancelled) setSourcesError("לא נמצאו מקורות.");
      })
      .finally(() => {
        if (!cancelled) setSourcesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [params.id, params.season]);

  const groupsByEpisode = useMemo(() => {
    const map = new Map<number, SourceGroup>();
    for (const group of groups) {
      if (group.episode) map.set(group.episode, group);
    }
    return map;
  }, [groups]);

  const bindingsByEpisode = useMemo(() => {
    const map = new Map<number, PlaybackBinding>();
    for (const binding of bindings) {
      map.set(binding.episode, binding);
    }
    return map;
  }, [bindings]);

  if (error) {
    return <p className="px-6 py-28 text-center text-[#f0c9c9]">{error}</p>;
  }
  if (!show) {
    return <TitleSkeleton />;
  }

  const seasons = show.payload.seasons || [];
  const heroImage = seasonPoster || show.backdrop_url;

  return (
    <div className="pb-16">
      <section className="relative min-h-[42vh] overflow-hidden">
        {heroImage ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={heroImage} alt="" className="absolute inset-0 h-full w-full object-cover opacity-45" />
        ) : (
          <div className="absolute inset-0 bg-[#181818]" />
        )}
        <div className="absolute inset-0 bg-gradient-to-t from-[#141414] via-[#141414]/55 to-black/20" />
        <div className="relative flex min-h-[42vh] flex-col justify-end px-4 pb-8 pt-24 md:px-10">
          <Link href={`/tv/${params.id}`} className="text-sm text-[#d0d0d0] hover:text-white">
            {show.title}
          </Link>
          <h1 className="mt-2 text-4xl font-black">עונה {params.season}</h1>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            {seasons.map((season) => {
              const active = String(season.season_number) === params.season;
              return (
                <Link
                  key={season.season_number}
                  href={`/tv/${params.id}/season/${season.season_number}`}
                  className={`rounded-sm px-3 py-1.5 text-sm font-semibold ${
                    active ? "btn-primary" : "btn-secondary"
                  }`}
                >
                  {season.season_number}
                </Link>
              );
            })}
          </div>
        </div>
      </section>

      <div className="space-y-2 px-4 md:px-10">
        {sourcesError ? <p className="mb-4 text-sm text-[#f0c9c9]">{sourcesError}</p> : null}
        {episodes.map((episode) => {
          const group = groupsByEpisode.get(episode.episode_number);
          const qualities = group?.qualities || [];
          const binding = bindingsByEpisode.get(episode.episode_number);
          return (
            <article
              key={episode.episode_number}
              className="rounded-sm bg-[#181818] p-3"
            >
            <div className="grid grid-cols-[36px_112px_1fr_auto] items-center gap-3 md:grid-cols-[48px_160px_1fr_auto]">
              <p className="text-2xl font-semibold text-[#b3b3b3]">{episode.episode_number}</p>
              <div className="overflow-hidden rounded-sm bg-[#222]">
                {episode.still_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={episode.still_url} alt="" className="aspect-video w-full object-cover" />
                ) : (
                  <div className="flex aspect-video items-center justify-center text-sm text-[#808080]">
                    {episode.episode_number}
                  </div>
                )}
              </div>
              <div>
                <h2 className="font-semibold">{episode.name}</h2>
                {episode.overview ? (
                  <p className="mt-1 line-clamp-2 text-sm text-[#b3b3b3]">{episode.overview}</p>
                ) : null}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {sourcesLoading ? (
                  <div className="skeleton h-9 w-16 rounded-sm" />
                ) : binding?.parts.length ? (
                  <Link
                    href={playHref({
                      mediaType: "tv",
                      tmdbId: Number(params.id),
                      season: Number(params.season),
                      episode: episode.episode_number,
                    })}
                    className="btn-primary rounded-sm px-3 py-1.5 text-sm font-semibold"
                  >
                    נגן
                  </Link>
                ) : qualities.length ? (
                  qualities.map((quality, index) => (
                    <Link
                      key={quality.quality}
                      href={playHref({
                        mediaType: "tv",
                        tmdbId: Number(params.id),
                        season: Number(params.season),
                        episode: episode.episode_number,
                        quality: quality.quality,
                      })}
                      className={`rounded-sm px-3 py-1.5 text-sm font-semibold ${
                        index === 0 ? "btn-primary" : "btn-secondary"
                      }`}
                    >
                      {qualities.length === 1 ? "נגן" : qualityLabel(quality.quality)}
                    </Link>
                  ))
                ) : (
                  <span className="text-sm text-[#b3b3b3]">אין מקור</span>
                )}
                <button
                  type="button"
                  onClick={() =>
                    setOpenEpisode((current) => (current === episode.episode_number ? null : episode.episode_number))
                  }
                  className="text-sm text-[#b3b3b3] hover:text-white"
                >
                  מקור
                </button>
              </div>
            </div>
            {openEpisode === episode.episode_number ? (
              <div className="mt-4 border-t border-white/10 pt-4">
                <div className="space-y-8">
                  <SourceSettings
                    mediaType="tv"
                    tmdbId={Number(params.id)}
                    season={Number(params.season)}
                    episode={episode.episode_number}
                    onSaved={() => {
                      void api.seasonBindings(params.id, Number(params.season)).then((payload) => {
                        setBindings(payload.items || []);
                      });
                    }}
                  />
                  <SubtitleSettings
                    mediaType="tv"
                    tmdbId={Number(params.id)}
                    season={Number(params.season)}
                    episode={episode.episode_number}
                  />
                </div>
              </div>
            ) : null}
            </article>
          );
        })}
      </div>

      <TitleSettings mediaType="tv" tmdbId={Number(params.id)} season={Number(params.season)} />
    </div>
  );
}
