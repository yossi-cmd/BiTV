"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import {
  SUBTITLE_LANGUAGES,
  SUBTITLE_SIZES,
  formatOffset,
  getEpisodeSubtitlesEnabled,
  getSeasonSubtitleOffset,
  getSubtitleLanguage,
  getSubtitleOffset,
  getSubtitleSize,
  getTitleSubtitleOffset,
  getTitleSubtitlesEnabled,
  setEpisodeSubtitlesEnabled,
  setSeasonSubtitleOffset,
  setSubtitleLanguage,
  setSubtitleOffset,
  setSubtitleSize,
  setTitleSubtitleOffset,
  setTitleSubtitlesEnabled,
  type SubtitleLanguage,
  type SubtitleSize,
} from "@/lib/subtitles";

type Scope = {
  mediaType: "movie" | "tv";
  tmdbId: number;
  season?: number;
  episode?: number;
};

export function SubtitleSettings({
  mediaType,
  tmdbId,
  season = 0,
  episode = 0,
  compact = false,
}: Scope & { compact?: boolean }) {
  const playbackScope = Boolean(episode || mediaType === "movie");
  const seasonScope = mediaType === "tv" && Boolean(season) && !episode;
  const [enabled, setEnabled] = useState(true);
  const [language, setLanguage] = useState<SubtitleLanguage>("he");
  const [size, setSize] = useState<SubtitleSize>("md");
  const [offset, setOffset] = useState(0);
  const [subtitleFiles, setSubtitleFiles] = useState<
    { id: string; provider: string; subtitle_id: string; release_name?: string | null; automatic?: boolean; matched?: boolean }[]
  >([]);
  const [selectedFile, setSelectedFile] = useState("auto");
  const [filesLoading, setFilesLoading] = useState(false);
  const [filesError, setFilesError] = useState<string | null>(null);

  useEffect(() => {
    function sync() {
      setLanguage(getSubtitleLanguage());
      setSize(getSubtitleSize());
      if (playbackScope) {
        setOffset(getSubtitleOffset(mediaType, tmdbId, season, episode));
        setEnabled(getEpisodeSubtitlesEnabled(mediaType, tmdbId, season, episode));
      } else if (seasonScope) {
        setOffset(getSeasonSubtitleOffset(tmdbId, season));
        setEnabled(getTitleSubtitlesEnabled(mediaType, tmdbId));
      } else {
        setOffset(getTitleSubtitleOffset(mediaType, tmdbId));
        setEnabled(getTitleSubtitlesEnabled(mediaType, tmdbId));
      }
    }
    sync();
    window.addEventListener("bitv-subtitles", sync);
    return () => window.removeEventListener("bitv-subtitles", sync);
  }, [mediaType, tmdbId, season, episode, playbackScope, seasonScope]);

  useEffect(() => {
    if (!playbackScope) {
      setSubtitleFiles([]);
      setSelectedFile("auto");
      return;
    }
    let cancelled = false;
    setFilesLoading(true);
    setFilesError(null);
    api
      .subtitleOptions(mediaType, tmdbId, language, season, episode)
      .then((payload) => {
        if (cancelled) return;
        setSubtitleFiles(payload.items || []);
        setSelectedFile(payload.selected?.id || "auto");
      })
      .catch(() => {
        if (!cancelled) setFilesError("לא הצלחנו לטעון את קבצי הכתוביות.");
      })
      .finally(() => {
        if (!cancelled) setFilesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [mediaType, tmdbId, season, episode, language, playbackScope]);

  async function chooseSubtitleFile(value: string) {
    setSelectedFile(value);
    setFilesError(null);
    try {
      if (value === "auto") {
        await api.clearSubtitleBinding(mediaType, tmdbId, language, season, episode);
      } else {
        const chosen = subtitleFiles.find((item) => item.id === value);
        if (!chosen) return;
        await api.saveSubtitleBinding({
          media_type: mediaType,
          tmdb_id: tmdbId,
          season,
          episode,
          language,
          provider: chosen.provider,
          subtitle_id: chosen.subtitle_id,
        });
      }
      window.dispatchEvent(new Event("bitv-subtitles"));
    } catch {
      setFilesError("לא הצלחנו לשמור את קובץ הכתוביות.");
    }
  }

  function toggleEnabled() {
    const next = !enabled;
    if (playbackScope) {
      setEpisodeSubtitlesEnabled(mediaType, tmdbId, season, episode, next);
    } else {
      setTitleSubtitlesEnabled(mediaType, tmdbId, next);
    }
  }

  function saveOffset(next: number) {
    if (playbackScope) {
      setSubtitleOffset(mediaType, tmdbId, season, episode, next);
      return;
    }
    if (seasonScope) {
      setSeasonSubtitleOffset(tmdbId, season, next);
      return;
    }
    setTitleSubtitleOffset(mediaType, tmdbId, next);
  }

  const offsetHint = playbackScope
    ? mediaType === "movie"
      ? "הקיזוז נשמר לסרט הזה בלבד."
      : "הקיזוז נשמר לפרק הזה בלבד."
    : seasonScope
      ? "הקיזוז נשמר לעונה הזו, אלא אם שינית פרק."
      : mediaType === "movie"
        ? "הקיזוז נשמר לסרט הזה."
        : "הקיזוז נשמר לסדרה הזו, אלא אם שינית עונה או פרק.";

  return (
    <div className={`space-y-5 ${compact ? "" : "max-w-xl"}`}>
      <div className="flex items-center justify-between gap-4">
        <div>
          <p className="font-title font-semibold">כתוביות</p>
          <p className="text-sm text-[#b3b3b3]">
            {playbackScope ? "אפשר לכבות אם הטקסט כבר מוטמע בווידאו." : "חל על הסדרה או הסרט, אלא אם שינית פרק."}
          </p>
        </div>
        <button
          type="button"
          onClick={toggleEnabled}
          className={`rounded-full px-4 py-1.5 text-sm font-semibold ${enabled ? "btn-primary" : "btn-secondary"}`}
        >
          {enabled ? "פעילות" : "כבויות"}
        </button>
      </div>

      {playbackScope ? (
        <label className="block space-y-2">
          <span className="text-sm text-[#b3b3b3]">בחר קובץ כתוביות</span>
          <select
            value={selectedFile}
            onChange={(event) => void chooseSubtitleFile(event.target.value)}
            disabled={filesLoading}
            className="w-full rounded-sm border border-white/15 bg-black/40 px-3 py-2 text-sm outline-none"
          >
            <option value="auto">בחירה אוטומטית</option>
            {subtitleFiles.map((item) => (
              <option key={item.id} value={item.id}>
                {item.release_name || item.id}
                {item.automatic ? " · אוטומטי" : ""}
                {item.matched === false ? " · ייתכן שלא תואם" : ""}
              </option>
            ))}
          </select>
          {filesLoading ? <p className="text-sm text-[#b3b3b3]">טוען קבצי כתוביות...</p> : null}
          {filesError ? <p className="text-sm text-[#f0c9c9]">{filesError}</p> : null}
        </label>
      ) : null}

      <label className="block space-y-2">
        <span className="text-sm text-[#b3b3b3]">שפה · חל על כל האתר</span>
        <select
          value={language}
          onChange={(event) => setSubtitleLanguage(event.target.value as SubtitleLanguage)}
          className="w-full rounded-sm border border-white/15 bg-black/40 px-3 py-2 text-sm outline-none"
        >
          {SUBTITLE_LANGUAGES.map((item) => (
            <option key={item.code} value={item.code}>
              {item.label}
            </option>
          ))}
        </select>
      </label>

      <div className="space-y-2">
        <span className="text-sm text-[#b3b3b3]">גודל · חל על כל האתר</span>
        <div className="flex flex-wrap gap-2">
          {SUBTITLE_SIZES.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setSubtitleSize(item.id)}
              className={`rounded-sm px-3 py-1.5 text-sm font-semibold ${
                size === item.id ? "btn-primary" : "btn-secondary"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-sm text-[#b3b3b3]">קיזוז זמן</span>
          <span className="text-sm font-semibold">{formatOffset(offset)}</span>
        </div>
        <p className="text-sm text-[#b3b3b3]">{offsetHint}</p>
        <div className="flex flex-wrap gap-2">
          {[-5, -1, -0.5, -0.1, 0.1, 0.5, 1, 5].map((delta) => (
            <button
              key={delta}
              type="button"
              onClick={() => saveOffset(offset + delta)}
              className="btn-secondary rounded-sm px-3 py-1.5 text-sm font-semibold"
            >
              {delta > 0 ? `+${delta}` : delta}
            </button>
          ))}
        </div>
        <label className="block space-y-2">
          <span className="text-sm text-[#b3b3b3]">קיזוז מדויק בשניות</span>
          <input
            type="number"
            step="0.1"
            value={offset}
            onChange={(event) => saveOffset(Number(event.target.value) || 0)}
            className="w-full rounded-sm border border-white/15 bg-black/40 px-3 py-2 text-sm outline-none"
          />
        </label>
        <button
          type="button"
          onClick={() => saveOffset(0)}
          className="text-sm text-[#b3b3b3] hover:text-white"
        >
          איפוס קיזוז
        </button>
      </div>
    </div>
  );
}
