export type MediaType = "movie" | "tv";

export type TitleCard = {
  media_type: MediaType;
  tmdb_id: number;
  title: string;
  original_title?: string | null;
  year?: number | null;
  overview?: string | null;
  poster_url?: string | null;
  backdrop_url?: string | null;
  vote_average?: number | null;
};

export type CastMember = {
  id?: number | null;
  name: string;
  character?: string | null;
  profile_url?: string | null;
};

export type PersonDetails = {
  id: number;
  name: string;
  biography?: string | null;
  profile_url?: string | null;
  credits: TitleCard[];
};

export type ContinueItem = TitleCard & {
  season: number;
  episode: number;
  label: string;
  position_seconds?: number;
};

export type SeasonSummary = {
  season_number: number;
  name: string;
  episode_count?: number | null;
  poster_url?: string | null;
};

export type TitleDetails = TitleCard & {
  imdb_id?: string | null;
  english_title?: string | null;
  payload: {
    genres?: string[];
    runtime?: number | null;
    cast?: CastMember[];
    directors?: string[];
    seasons?: SeasonSummary[];
    season_count?: number | null;
    episode_count?: number | null;
    imdb_url?: string | null;
    tmdb_url?: string | null;
  };
};

export type HomeResponse = {
  hero: TitleCard | null;
  rows: { id: string; title: string; items: TitleCard[] }[];
};

export type SourceHit = {
  source_key: string;
  source_title: string;
  message_id: number;
  file_name?: string | null;
  mime_type?: string | null;
  size_bytes?: number | null;
  season?: number | null;
  episode?: number | null;
  quality?: string | null;
  kind?: string | null;
  playback_path: string;
  caption?: string | null;
  matched?: boolean;
};

export type PlaybackPlan = {
  bound: boolean;
  parts: SourceHit[];
};

export type PlaybackBinding = {
  media_type: MediaType;
  tmdb_id: number;
  season: number;
  episode: number;
  parts: SourceHit[];
  updated_at?: string;
};

export type SourcesResponse = {
  sources: SourceHit[];
  groups: SourceGroup[];
  playback?: PlaybackPlan;
  binding?: PlaybackBinding | null;
};

export type SourceQualityGroup = {
  quality: string;
  sources: SourceHit[];
};

export type SourceGroup = {
  season?: number | null;
  episode?: number | null;
  episode_name?: string | null;
  kind?: string | null;
  source_count?: number;
  qualities: SourceQualityGroup[];
};

export type Episode = {
  episode_number: number;
  name: string;
  overview?: string | null;
  runtime?: number | null;
  still_url?: string | null;
};

export type NextEpisode = {
  tmdb_id: number;
  season: number;
  episode: number;
  name?: string | null;
  series_completed: boolean;
  started: boolean;
  progress?: {
    position_seconds: number;
    duration_seconds: number;
    completed: boolean;
  } | null;
};

export type ProgressUpdate = {
  media_type: MediaType;
  tmdb_id: number;
  season?: number;
  episode?: number;
  position_seconds: number;
  duration_seconds: number;
  completed?: boolean;
};

export type WatchContext = {
  mediaType: MediaType;
  tmdbId: number;
  season?: number;
  episode?: number;
};
