"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { PosterCard } from "@/components/PosterCard";
import { GridSkeleton } from "@/components/Skeletons";
import { api } from "@/lib/api";
import type { TitleCard } from "@/lib/types";

export function SearchClient() {
  const router = useRouter();
  const params = useSearchParams();
  const initialQuery = params.get("q") || "";
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<TitleCard[]>([]);
  const [loading, setLoading] = useState(Boolean(initialQuery));
  const [error, setError] = useState<string | null>(null);
  const submitted = useMemo(() => params.get("q") || "", [params]);

  useEffect(() => {
    setQuery(initialQuery);
  }, [initialQuery]);

  useEffect(() => {
    if (!submitted) {
      setResults([]);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .search(submitted, "fast")
      .then((payload) => {
        if (!cancelled) setResults(payload.results);
      })
      .catch(() => {
        if (!cancelled) setError("החיפוש נכשל.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [submitted]);

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    const value = query.trim();
    if (!value) return;
    router.push(`/search?q=${encodeURIComponent(value)}`);
  }

  return (
    <div className="px-4 pb-16 pt-24 md:px-10">
      <form onSubmit={onSubmit} className="mb-8 max-w-xl">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="סרטים, סדרות..."
          className="w-full border-b border-white/30 bg-transparent py-3 text-2xl outline-none placeholder:text-[#666]"
        />
      </form>

      {error ? <p className="text-[#f0c9c9]">{error}</p> : null}
      {loading ? <GridSkeleton /> : null}

      {!loading && submitted && !results.length && !error ? (
        <p className="text-[#b3b3b3]">לא נמצאו תוצאות.</p>
      ) : null}

      {!loading && results.length ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-6">
          {results.map((item) => (
            <PosterCard key={`${item.media_type}-${item.tmdb_id}`} item={item} fluid />
          ))}
        </div>
      ) : null}
    </div>
  );
}
