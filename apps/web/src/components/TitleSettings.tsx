"use client";

import { useState } from "react";
import { SourceSettings } from "@/components/SourceSettings";
import { SubtitleSettings } from "@/components/SubtitleSettings";

export function TitleSettings({
  mediaType,
  tmdbId,
  season,
  episode,
}: {
  mediaType: "movie" | "tv";
  tmdbId: number;
  season?: number;
  episode?: number;
}) {
  const [open, setOpen] = useState(false);
  const canBindSource = mediaType === "movie" || Boolean(season && episode);

  return (
    <section className="border-t border-white/10 px-4 py-6 md:px-10">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="text-sm text-[#b3b3b3] hover:text-white"
      >
        {open ? "סגור הגדרות" : "הגדרות"}
      </button>
      {open ? (
        <div className="mt-5 space-y-8 rounded-sm bg-[#181818] p-5">
          {canBindSource ? (
            <SourceSettings mediaType={mediaType} tmdbId={tmdbId} season={season} episode={episode} />
          ) : null}
          <SubtitleSettings mediaType={mediaType} tmdbId={tmdbId} season={season} episode={episode} />
        </div>
      ) : null}
    </section>
  );
}
