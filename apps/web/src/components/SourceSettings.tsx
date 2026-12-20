"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { formatBytes } from "@/lib/format";
import { qualityLabel, sourceLabel } from "@/lib/playback";
import type { SourceHit } from "@/lib/types";

function sameSource(a: SourceHit, b: SourceHit) {
  return a.source_key === b.source_key && a.message_id === b.message_id;
}

export function SourceSettings({
  mediaType,
  tmdbId,
  season = 0,
  episode = 0,
  onSaved,
}: {
  mediaType: "movie" | "tv";
  tmdbId: number;
  season?: number;
  episode?: number;
  onSaved?: () => void;
}) {
  const [options, setOptions] = useState<SourceHit[]>([]);
  const [parts, setParts] = useState<SourceHit[]>([]);
  const [bound, setBound] = useState(false);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  async function load(search?: string) {
    setLoading(true);
    setError(null);
    try {
      const payload = await api.sourceOptions(
        mediaType,
        String(tmdbId),
        mediaType === "tv" ? season : undefined,
        mediaType === "tv" ? episode : undefined,
        search,
      );
      setOptions(payload.options || []);
      if (payload.binding?.parts?.length) {
        setParts(payload.binding.parts);
        setBound(true);
      } else {
        setParts([]);
        setBound(false);
      }
    } catch {
      setError("לא הצלחנו לטעון את רשימת המקורות.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, [mediaType, tmdbId, season, episode]);

  function addPart(source: SourceHit) {
    setParts((current) => (current.some((item) => sameSource(item, source)) ? current : [...current, source]));
    setStatus(null);
  }

  function movePart(index: number, direction: -1 | 1) {
    setParts((current) => {
      const next = [...current];
      const target = index + direction;
      if (target < 0 || target >= next.length) return current;
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
    setStatus(null);
  }

  async function save() {
    if (!parts.length) {
      setError("צריך לבחור לפחות מקור אחד.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.saveBinding(mediaType, String(tmdbId), {
        season: mediaType === "tv" ? season : 0,
        episode: mediaType === "tv" ? episode : 0,
        parts,
      });
      setBound(true);
      setStatus(parts.length > 1 ? "החלקים נשמרו, והניגון יהיה כסרט אחד." : "המקור המדויק נשמר.");
      onSaved?.();
    } catch {
      setError("לא הצלחנו לשמור את המקור.");
    } finally {
      setSaving(false);
    }
  }

  async function reset() {
    setSaving(true);
    setError(null);
    try {
      await api.clearBinding(
        mediaType,
        String(tmdbId),
        mediaType === "tv" ? season : undefined,
        mediaType === "tv" ? episode : undefined,
      );
      setParts([]);
      setBound(false);
      setStatus("חזרנו לבחירה האוטומטית.");
      onSaved?.();
    } catch {
      setError("לא הצלחנו לאפס את המקור.");
    } finally {
      setSaving(false);
    }
  }

  function onSearch(event: FormEvent) {
    event.preventDefault();
    void load(query.trim() || undefined);
  }

  return (
    <div className="space-y-5">
      <div>
        <p className="font-title font-semibold">מקור מדויק</p>
        <p className="mt-1 text-sm text-[#b3b3b3]">
          אפשר לבחור קובץ מסוים, או לחבר כמה חלקים לפי הסדר. בניגון זה יופיע כסרט אחד ארוך.
        </p>
      </div>

      {parts.length ? (
        <div className="space-y-2">
          <p className="text-sm text-[#b3b3b3]">{bound ? "המקור השמור" : "החלקים שנבחרו"}</p>
          {parts.map((part, index) => (
            <div key={`${part.source_key}-${part.message_id}`} className="flex items-center gap-2 rounded-sm bg-black/30 p-3">
              <span className="w-6 text-sm text-[#b3b3b3]">{index + 1}</span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{sourceLabel(part)}</p>
                <p className="text-xs text-[#8c8c8c]">
                  {part.source_title} · {qualityLabel(part.quality || "unknown")} · {formatBytes(part.size_bytes)}
                </p>
              </div>
              <button type="button" onClick={() => movePart(index, -1)} className="btn-secondary rounded-sm px-2 py-1 text-xs">
                למעלה
              </button>
              <button type="button" onClick={() => movePart(index, 1)} className="btn-secondary rounded-sm px-2 py-1 text-xs">
                למטה
              </button>
              <button
                type="button"
                onClick={() => setParts((current) => current.filter((item) => !sameSource(item, part)))}
                className="text-xs text-[#b3b3b3] hover:text-white"
              >
                הסר
              </button>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-sm text-[#b3b3b3]">כרגע נבחר אוטומטית המקור הגדול ביותר.</p>
      )}

      <div className="flex flex-wrap gap-2">
        <button type="button" onClick={() => void save()} disabled={saving || !parts.length} className="btn-primary rounded-sm px-4 py-2 text-sm font-semibold disabled:opacity-50">
          שמור מקור
        </button>
        <button type="button" onClick={() => void reset()} disabled={saving} className="btn-secondary rounded-sm px-4 py-2 text-sm font-semibold">
          חזרה לאוטומטי
        </button>
      </div>

      <form onSubmit={onSearch} className="flex gap-2">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="חיפוש קובץ לפי שם"
          className="w-full rounded-sm border border-white/15 bg-black/40 px-3 py-2 text-sm outline-none"
        />
        <button type="submit" className="btn-secondary rounded-sm px-4 py-2 text-sm font-semibold">
          חפש
        </button>
      </form>

      {loading ? <p className="text-sm text-[#b3b3b3]">טוען מקורות...</p> : null}
      {error ? <p className="text-sm text-[#f0c9c9]">{error}</p> : null}
      {status ? <p className="text-sm text-[#b3b3b3]">{status}</p> : null}

      <div className="max-h-80 space-y-2 overflow-y-auto">
        {options.map((option) => {
          const selected = parts.some((item) => sameSource(item, option));
          return (
            <button
              key={`${option.source_key}-${option.message_id}`}
              type="button"
              onClick={() => addPart(option)}
              disabled={selected}
              className="flex w-full items-start justify-between gap-3 rounded-sm bg-black/25 p-3 text-start hover:bg-black/40 disabled:opacity-50"
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{sourceLabel(option)}</p>
                <p className="text-xs text-[#8c8c8c]">
                  {option.source_title} · {qualityLabel(option.quality || "unknown")} · {formatBytes(option.size_bytes)}
                  {option.matched ? " · מותאם" : ""}
                </p>
              </div>
              <span className="shrink-0 text-xs text-[#b3b3b3]">{selected ? "נבחר" : "הוסף"}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
