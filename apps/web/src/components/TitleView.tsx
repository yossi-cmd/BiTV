"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { SourceList } from "@/components/SourceList";
import { TitleSettings } from "@/components/TitleSettings";
import { TitleSkeleton } from "@/components/Skeletons";
import { api } from "@/lib/api";
import type { MediaType, NextEpisode, PlaybackPlan, SourceGroup, SourceHit, TitleDetails } from "@/lib/types";

export function TitleView({ mediaType, id }: { mediaType: MediaType; id: string }) {
  const [title, setTitle] = useState<TitleDetails | null>(null);
  const [sources, setSources] = useState<SourceHit[]>([]);
  const [groups, setGroups] = useState<SourceGroup[]>([]);
  const [playback, setPlayback] = useState<PlaybackPlan | undefined>();
  const [error, setError] = useState<string | null>(null);
  const [sourcesLoading, setSourcesLoading] = useState(true);
  const [sourcesError, setSourcesError] = useState<string | null>(null);
  const [nextEpisode, setNextEpisode] = useState<NextEpisode | null>(null);

  useEffect(() => {
    setTitle(null);
    setError(null);
    setSources([]);
    setGroups([]);
    setPlayback(undefined);
    setSourcesError(null);
    setNextEpisode(null);
    setSourcesLoading(true);
    api
      .title(mediaType, id)
      .then(setTitle)
      .catch(() => setError("לא הצלחנו לטעון את הכותר."));
  }, [mediaType, id]);

  useEffect(() => {
    let cancelled = false;

    async function loadSources() {
      setSourcesLoading(true);
      setSourcesError(null);
      try {
        if (mediaType === "tv") {
          const next = await api.nextEpisode(id);
          if (cancelled) return;
          setNextEpisode(next);
          const payload = await api.sources("tv", id, next.season, next.episode);
          if (cancelled) return;
          setSources(payload.sources);
          setGroups(payload.groups || []);
          setPlayback(payload.playback);
        } else {
          const payload = await api.sources(mediaType, id);
          if (cancelled) return;
          setSources(payload.sources);
          setGroups(payload.groups || []);
          setPlayback(payload.playback);
        }
      } catch {
        if (!cancelled) setSourcesError("לא נמצא מקור כרגע.");
      } finally {
        if (!cancelled) setSourcesLoading(false);
      }
    }

    loadSources();
    return () => {
      cancelled = true;
    };
  }, [mediaType, id]);

  if (error) {
    return <p className="px-6 py-28 text-center text-[#f0c9c9]">{error}</p>;
  }
  if (!title) {
    return <TitleSkeleton />;
  }

  const payload = title.payload || {};
  const playLabel =
    mediaType === "tv" && nextEpisode
      ? nextEpisode.started
        ? `עונה ${nextEpisode.season} פרק ${nextEpisode.episode}`
        : "פרק 1"
      : "צפה";

  return (
    <div className="pb-16">
      <section className="relative min-h-[72vh] overflow-hidden">
        {title.backdrop_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={title.backdrop_url} alt="" className="absolute inset-0 h-full w-full object-cover" />
        ) : (
          <div className="absolute inset-0 bg-[#181818]" />
        )}
        <div className="absolute inset-0 bg-gradient-to-l from-[#141414] via-[#141414]/60 to-transparent" />
        <div className="absolute inset-0 bg-gradient-to-t from-[#141414] via-transparent to-black/25" />
        <div className="relative flex min-h-[72vh] flex-col justify-end px-4 pb-16 md:px-10">
          <h1 className="max-w-3xl text-4xl font-black md:text-6xl">{title.title}</h1>
          <p className="mt-4 max-w-xl text-base leading-7 text-[#e5e5e5] line-clamp-2">
            {title.overview || ""}
          </p>
          <div className="mt-6 space-y-3">
            <p className="text-sm text-[#b3b3b3]">{playLabel}</p>
            <SourceList
              sources={sources}
              groups={groups}
              playback={playback}
              loading={sourcesLoading || (mediaType === "tv" && !nextEpisode && !sourcesError)}
              error={sourcesError}
              watchContext={{
                mediaType,
                tmdbId: Number(id),
                season: mediaType === "tv" ? nextEpisode?.season : 0,
                episode: mediaType === "tv" ? nextEpisode?.episode : 0,
              }}
            />
          </div>
        </div>
      </section>

      <div className="space-y-10 px-4 md:px-10">
        {mediaType === "tv" && payload.seasons?.length ? (
          <section className="flex flex-wrap gap-2">
            {payload.seasons.map((season) => (
              <Link
                key={season.season_number}
                href={`/tv/${id}/season/${season.season_number}`}
                className="btn-secondary rounded-sm px-4 py-2 text-sm hover:bg-white/25"
              >
                עונה {season.season_number}
              </Link>
            ))}
          </section>
        ) : null}

        {payload.cast?.length ? (
          <section className="space-y-4">
            <h2 className="text-lg font-semibold">שחקנים</h2>
            <div className="row-scroll">
              {payload.cast.map((person) => {
                const content = (
                  <>
                    <div className="aspect-square overflow-hidden rounded-full bg-[#222]">
                      {person.profile_url ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={person.profile_url} alt={person.name} className="h-full w-full object-cover" />
                      ) : null}
                    </div>
                    <p className="mt-2 text-sm font-medium">{person.name}</p>
                    {person.character ? <p className="text-xs text-[#b3b3b3]">{person.character}</p> : null}
                  </>
                );
                return person.id ? (
                  <Link key={`${person.id}-${person.character}`} href={`/person/${person.id}`} className="w-24 shrink-0">
                    {content}
                  </Link>
                ) : (
                  <div key={`${person.name}-${person.character}`} className="w-24 shrink-0">
                    {content}
                  </div>
                );
              })}
            </div>
          </section>
        ) : null}
      </div>

      <TitleSettings
        mediaType={mediaType}
        tmdbId={Number(id)}
        season={mediaType === "tv" ? nextEpisode?.season : undefined}
        episode={mediaType === "tv" ? nextEpisode?.episode : undefined}
      />
    </div>
  );
}
