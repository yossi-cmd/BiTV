function apiBase() {
  return process.env.NEXT_PUBLIC_API_URL || "";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase()}${path}`, { cache: "no-store", ...init });
  if (!response.ok) {
    throw new Error(`API ${response.status} for ${path}`);
  }
  return response.json() as Promise<T>;
}

export function apiUrl(path: string) {
  return `${apiBase()}${path}`;
}

export const api = {
  home: () => request<import("./types").HomeResponse>("/api/home"),
  continueWatching: () => request<{ items: import("./types").ContinueItem[] }>("/api/continue"),
  person: (id: string) => request<import("./types").PersonDetails>(`/api/people/${id}`),
  search: (q: string, mode: "fast" | "full") =>
    request<{
      results: import("./types").TitleCard[];
      sources: import("./types").SourceHit[];
      groups: import("./types").SourceGroup[];
      matched_title?: { media_type: import("./types").MediaType; tmdb_id: number; title: string };
    }>(`/api/search?q=${encodeURIComponent(q)}&mode=${mode}`),
  title: (mediaType: string, id: string) =>
    request<import("./types").TitleDetails>(`/api/titles/${mediaType}/${id}`),
  season: (id: string, season: string) =>
    request<{
      show: import("./types").TitleDetails;
      season: {
        name: string;
        poster_url?: string | null;
        payload: { episodes: import("./types").Episode[] };
      };
    }>(
      `/api/titles/tv/${id}/seasons/${season}`,
    ),
  sources: (mediaType: string, id: string, season?: number, episode?: number) => {
    const params = new URLSearchParams();
    if (season) params.set("season", String(season));
    if (episode) params.set("episode", String(episode));
    const suffix = params.toString() ? `?${params}` : "";
    return request<import("./types").SourcesResponse>(`/api/titles/${mediaType}/${id}/sources${suffix}`);
  },
  sourceOptions: (mediaType: string, id: string, season?: number, episode?: number, q?: string) => {
    const params = new URLSearchParams();
    if (season) params.set("season", String(season));
    if (episode) params.set("episode", String(episode));
    if (q) params.set("q", q);
    const suffix = params.toString() ? `?${params}` : "";
    return request<{
      options: import("./types").SourceHit[];
      binding?: import("./types").PlaybackBinding | null;
      playback?: import("./types").PlaybackPlan;
    }>(`/api/titles/${mediaType}/${id}/source-options${suffix}`);
  },
  saveBinding: (
    mediaType: string,
    id: string,
    payload: { season?: number; episode?: number; parts: import("./types").SourceHit[] },
  ) =>
    request<{ ok: boolean; binding: import("./types").PlaybackBinding }>(
      `/api/titles/${mediaType}/${id}/binding`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          season: payload.season || 0,
          episode: payload.episode || 0,
          parts: payload.parts.map((part) => ({
            source_key: part.source_key,
            message_id: part.message_id,
            source_title: part.source_title,
            file_name: part.file_name,
            mime_type: part.mime_type,
            size_bytes: part.size_bytes,
            quality: part.quality,
            caption: part.caption,
          })),
        }),
      },
    ),
  seasonBindings: (id: string, season: number) =>
    request<{ items: import("./types").PlaybackBinding[] }>(`/api/titles/tv/${id}/bindings?season=${season}`),
  clearBinding: (mediaType: string, id: string, season?: number, episode?: number) => {
    const params = new URLSearchParams();
    if (season) params.set("season", String(season));
    if (episode) params.set("episode", String(episode));
    const suffix = params.toString() ? `?${params}` : "";
    return request<{ ok: boolean }>(`/api/titles/${mediaType}/${id}/binding${suffix}`, { method: "DELETE" });
  },
  nextEpisode: (id: string) =>
    request<import("./types").NextEpisode>(`/api/titles/tv/${id}/next`),
  followingEpisode: (id: string, season: number, episode: number) =>
    request<import("./types").NextEpisode>(
      `/api/titles/tv/${id}/following?season=${season}&episode=${episode}`,
    ),
  subtitleOptions: (mediaType: string, tmdbId: number, language: string, season = 0, episode = 0) =>
    request<{
      items: {
        id: string;
        provider: string;
        subtitle_id: string;
        release_name?: string | null;
        duration_s?: number | null;
        matched?: boolean;
        automatic?: boolean;
      }[];
      selected?: { id: string; provider: string; subtitle_id: string; release_name?: string | null } | null;
      automatic?: { id: string; release_name?: string | null } | null;
    }>(
      `/api/subtitles/options?media_type=${mediaType}&tmdb_id=${tmdbId}&language=${language}&season=${season}&episode=${episode}`,
    ),
  saveSubtitleBinding: (payload: {
    media_type: string;
    tmdb_id: number;
    season?: number;
    episode?: number;
    language: string;
    provider: string;
    subtitle_id: string;
  }) =>
    request<{ ok: boolean }>(`/api/subtitles/binding`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  clearSubtitleBinding: (mediaType: string, tmdbId: number, language: string, season = 0, episode = 0) =>
    request<{ ok: boolean }>(
      `/api/subtitles/binding?media_type=${mediaType}&tmdb_id=${tmdbId}&language=${language}&season=${season}&episode=${episode}`,
      { method: "DELETE" },
    ),
  progress: (mediaType: string, tmdbId: number, season = 0, episode = 0) =>
    request<{ progress: { position_seconds: number; duration_seconds: number; completed: boolean } | null }>(
      `/api/progress?media_type=${mediaType}&tmdb_id=${tmdbId}&season=${season}&episode=${episode}`,
    ),
  saveProgress: (payload: import("./types").ProgressUpdate) =>
    request<{ ok: boolean }>(`/api/progress`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
