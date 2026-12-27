"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  CaptionsIcon,
  CloseIcon,
  ExitFullscreenIcon,
  ForwardIcon,
  FullscreenIcon,
  MuteIcon,
  PauseIcon,
  PlayIcon,
  RewindIcon,
  VolumeIcon,
} from "@/components/PlayerIcons";
import { BrandWordmark } from "@/components/BrandLogo";
import { SubtitleSettings } from "@/components/SubtitleSettings";
import { api, apiUrl } from "@/lib/api";
import {
  getEpisodeSubtitlesEnabled,
  getSubtitleLanguage,
  getSubtitleOffset,
  getSubtitleSize,
  languageLabel,
  parseVtt,
  subtitleSizeValue,
  type ParsedCue,
} from "@/lib/subtitles";
import type { MediaType } from "@/lib/types";

function formatTime(value: number) {
  if (!Number.isFinite(value) || value < 0) return "0:00";
  const total = Math.floor(value);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  if (hours) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  }
  return `${minutes}:${String(seconds).padStart(2, "0")}`;
}

export function VideoPlayer({
  src,
  parts,
  backHref,
  mediaType,
  tmdbId,
  season,
  episode,
  startAt = 0,
  onEnded,
}: {
  src?: string;
  parts?: string[];
  backHref: string;
  mediaType: MediaType | null;
  tmdbId: number;
  season: number;
  episode: number;
  startAt?: number;
  onEnded?: () => void;
}) {
  const playlist = parts?.length ? parts : src ? [src] : [];
  const router = useRouter();
  const shellRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const hideTimer = useRef<number | null>(null);
  const lastSaved = useRef(0);
  const cuesRef = useRef<ParsedCue[]>([]);
  const trackRef = useRef<TextTrack | null>(null);
  const enabledRef = useRef(true);
  const offsetRef = useRef(0);
  const languageRef = useRef("he");
  const [failed, setFailed] = useState(false);
  const [playbackError, setPlaybackError] = useState<string | null>(null);
  const [subtitleError, setSubtitleError] = useState<string | null>(null);
  const [controlsVisible, setControlsVisible] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [muted, setMuted] = useState(false);
  const [volume, setVolume] = useState(1);
  const [fullscreen, setFullscreen] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [partIndex, setPartIndex] = useState(0);
  const [partDurations, setPartDurations] = useState<number[]>([]);
  const pendingSeek = useRef<number | null>(startAt > 5 ? startAt : null);
  const currentSrc = playlist[partIndex] || "";
  const [enabled, setEnabled] = useState(true);
  const [language, setLanguage] = useState("he");
  const [offset, setOffset] = useState(0);
  const [size, setSize] = useState(1.15);
  const [subtitleRevision, setSubtitleRevision] = useState(0);
  const wakeLock = useRef<WakeLockSentinel | null>(null);
  const subtitleSrc =
    mediaType && tmdbId
      ? apiUrl(
          `/api/subtitles?media_type=${mediaType}&tmdb_id=${tmdbId}&language=${language}&season=${season}&episode=${episode}`,
        )
      : null;

  function revealControls() {
    setControlsVisible(true);
    if (hideTimer.current) window.clearTimeout(hideTimer.current);
    hideTimer.current = window.setTimeout(() => {
      const video = videoRef.current;
      if (!settingsOpen && video && !video.paused) setControlsVisible(false);
    }, 2600);
  }

  function offsetBefore(index: number, durations = partDurations) {
    return durations.slice(0, index).reduce((sum, value) => sum + (value || 0), 0);
  }

  function overallDuration(durations = partDurations, fallback = 0) {
    if (!playlist.length) return fallback;
    if (durations.length >= playlist.length && durations.every((value) => value > 0)) {
      return durations.reduce((sum, value) => sum + value, 0);
    }
    return offsetBefore(partIndex, durations) + (fallback || durations[partIndex] || 0);
  }

  function overallPosition(video: HTMLVideoElement, durations = partDurations) {
    return offsetBefore(partIndex, durations) + video.currentTime;
  }

  function progressKey() {
    return `bitv.progress.${mediaType}.${tmdbId}.${season}.${episode}`;
  }

  function saveLocalProgress(position: number, completed: boolean) {
    if (!mediaType || !tmdbId) return;
    window.localStorage.setItem(progressKey(), completed ? "0" : String(position));
  }

  async function saveProgress(video: HTMLVideoElement, completed = false) {
    if (!mediaType || !tmdbId) return;
    const total = overallDuration(partDurations, video.duration || 0);
    const position = overallPosition(video);
    if (position < 2) return;
    saveLocalProgress(position, completed || (total > 0 && position / total >= 0.9));
    try {
      await api.saveProgress({
        media_type: mediaType,
        tmdb_id: tmdbId,
        season,
        episode,
        position_seconds: position,
        duration_seconds: total,
        completed,
      });
    } catch {
      // Playback should continue even if progress cannot be saved.
    }
  }

  function seekOverall(target: number) {
    const video = videoRef.current;
    if (!video) return;
    const total = overallDuration(partDurations, video.duration || 0);
    const clamped = Math.max(0, Math.min(total || target, target));
    let remaining = clamped;
    let nextIndex = 0;
    while (nextIndex < playlist.length - 1 && remaining > (partDurations[nextIndex] || 0) && (partDurations[nextIndex] || 0) > 0) {
      remaining -= partDurations[nextIndex] || 0;
      nextIndex += 1;
    }
    if (nextIndex !== partIndex) {
      pendingSeek.current = remaining;
      setPartIndex(nextIndex);
      return;
    }
    video.currentTime = remaining;
    setCurrent(clamped);
  }

  function applyCues() {
    const video = videoRef.current;
    if (!video) return;
    if (!trackRef.current) {
      trackRef.current =
        Array.from(video.textTracks).find((item) => item.kind === "subtitles") ||
        video.addTextTrack("subtitles", languageLabel(languageRef.current), languageRef.current);
    }
    for (const item of Array.from(video.textTracks)) {
      if (item !== trackRef.current) item.mode = "disabled";
    }
    const track = trackRef.current;
    track.mode = enabledRef.current ? "showing" : "disabled";
    while (track.cues && track.cues.length) {
      track.removeCue(track.cues[0]);
    }
    if (!enabledRef.current) return;
    const partOffset = offsetBefore(partIndex);
    for (const cue of cuesRef.current) {
      const start = Math.max(0, cue.start + offsetRef.current - partOffset);
      const end = Math.max(start + 0.05, cue.end + offsetRef.current - partOffset);
      if (end <= 0) continue;
      const nextCue = new VTTCue(start, end, cue.text);
      nextCue.snapToLines = false;
      nextCue.line = 82;
      track.addCue(nextCue);
    }
  }

  useEffect(() => {
    lastSaved.current = 0;
    setFailed(false);
    setSubtitleError(null);
    setPartIndex(0);
    setPartDurations([]);
    pendingSeek.current = startAt > 5 ? startAt : null;
    cuesRef.current = [];
    trackRef.current = null;
    if (startAt > 5 || !mediaType || !tmdbId) return;
    const local = Number(window.localStorage.getItem(progressKey()) || 0);
    if (local > 5) pendingSeek.current = local;
    void api
      .progress(mediaType, tmdbId, season, episode)
      .then((payload) => {
        if (payload.progress?.completed) {
          pendingSeek.current = null;
          return;
        }
        const remote = payload.progress?.position_seconds || 0;
        const next = Math.max(local, remote);
        if (next <= 5) return;
        const video = videoRef.current;
        if (video && video.duration > 0 && video.currentTime < 1) {
          seekOverall(next);
        } else {
          pendingSeek.current = next;
        }
      })
      .catch(() => undefined);
  }, [playlist.join("|"), startAt, subtitleSrc, mediaType, tmdbId, season, episode]);

  useEffect(() => {
    let cancelled = false;
    playlist.forEach((item, index) => {
      const probe = document.createElement("video");
      probe.preload = "metadata";
      probe.src = item;
      probe.onloadedmetadata = () => {
        if (cancelled || !probe.duration) return;
        setPartDurations((current) => {
          const next = [...current];
          next[index] = probe.duration;
          return next;
        });
      };
    });
    return () => {
      cancelled = true;
    };
  }, [playlist.join("|")]);

  useEffect(() => {
    setDuration(overallDuration(partDurations, videoRef.current?.duration || 0));
    applyCues();
  }, [partDurations, partIndex]);

  useEffect(() => {
    const target = pendingSeek.current;
    if (target == null || target <= 0) return;
    if (partDurations.filter((value) => value > 0).length < playlist.length) return;
    let remaining = target;
    let nextIndex = 0;
    while (nextIndex < playlist.length - 1 && remaining >= (partDurations[nextIndex] || 0)) {
      remaining -= partDurations[nextIndex] || 0;
      nextIndex += 1;
    }
    pendingSeek.current = remaining;
    if (nextIndex !== partIndex) setPartIndex(nextIndex);
  }, [partDurations, partIndex, playlist.length]);

  useEffect(() => {
    function sync() {
      const nextLanguage = getSubtitleLanguage();
      languageRef.current = nextLanguage;
      setLanguage(nextLanguage);
      setSize(subtitleSizeValue(getSubtitleSize()));
      if (mediaType && tmdbId) {
        const nextEnabled = getEpisodeSubtitlesEnabled(mediaType, tmdbId, season, episode);
        const nextOffset = getSubtitleOffset(mediaType, tmdbId, season, episode);
        enabledRef.current = nextEnabled;
        offsetRef.current = nextOffset;
        setEnabled(nextEnabled);
        setOffset(nextOffset);
      }
    }
    sync();
    function onSubtitleChange() {
      sync();
      setSubtitleRevision((value) => value + 1);
    }
    window.addEventListener("bitv-subtitles", onSubtitleChange);
    return () => window.removeEventListener("bitv-subtitles", onSubtitleChange);
  }, [mediaType, tmdbId, season, episode]);

  useEffect(() => {
    if (!subtitleSrc || !enabled) {
      cuesRef.current = [];
      applyCues();
      return;
    }
    let cancelled = false;
    fetch(`${subtitleSrc}&v=${subtitleRevision}`)
      .then(async (response) => {
        if (!response.ok) throw new Error("missing");
        return response.text();
      })
      .then((text) => {
        if (cancelled) return;
        cuesRef.current = parseVtt(text, language);
        setSubtitleError(cuesRef.current.length ? null : "לא נמצאו כתוביות לשפה הזו.");
        applyCues();
      })
      .catch(() => {
        if (!cancelled) {
          cuesRef.current = [];
          setSubtitleError("לא נמצאו כתוביות לשפה הזו.");
          applyCues();
        }
      });
    return () => {
      cancelled = true;
    };
  }, [subtitleSrc, enabled, language, subtitleRevision]);

  useEffect(() => {
    applyCues();
  }, [enabled, offset, language]);

  useEffect(() => {
    revealControls();
    return () => {
      if (hideTimer.current) window.clearTimeout(hideTimer.current);
    };
  }, [settingsOpen]);

  useEffect(() => {
    let cancelled = false;
    async function keepAwake() {
      try {
        if (!("wakeLock" in navigator)) return;
        wakeLock.current = await navigator.wakeLock.request("screen");
      } catch {
        // Some browsers block wake lock without a gesture.
      }
    }
    void keepAwake();
    function onVisible() {
      if (document.visibilityState === "visible" && !cancelled) void keepAwake();
    }
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisible);
      void wakeLock.current?.release();
      wakeLock.current = null;
    };
  }, []);

  useEffect(() => {
    function onFullscreen() {
      setFullscreen(Boolean(document.fullscreenElement));
    }
    document.addEventListener("fullscreenchange", onFullscreen);
    return () => document.removeEventListener("fullscreenchange", onFullscreen);
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const video = videoRef.current;
      if (!video) return;
      revealControls();
      if (event.key === " " || event.key === "k" || event.key === "Enter" || event.key === "MediaPlayPause") {
        event.preventDefault();
        if (video.paused) void video.play();
        else video.pause();
      }
      if (event.key === "ArrowRight" || event.key === "MediaFastForward") {
        seekOverall(overallPosition(video) + 10);
      }
      if (event.key === "ArrowLeft" || event.key === "MediaRewind") {
        seekOverall(overallPosition(video) - 10);
      }
      if (event.key === "ArrowUp" || event.key === "ArrowDown") {
        event.preventDefault();
        setSettingsOpen(event.key === "ArrowUp");
      }
      if (event.key === "f") void shellRef.current?.requestFullscreen?.();
      if (event.key === "m") video.muted = !video.muted;
      if (event.key === "Escape" || event.key === "Backspace" || event.key === "BrowserBack") {
        event.preventDefault();
        if (settingsOpen) setSettingsOpen(false);
        else router.push(backHref);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [backHref, router, settingsOpen]);

  const progress = duration ? (current / duration) * 100 : 0;

  return (
    <div
      ref={shellRef}
      className="player-shell relative h-screen overflow-hidden bg-black"
      style={{ ["--cue-size" as string]: `${size}rem` }}
      onMouseMove={revealControls}
      onMouseLeave={() => {
        if (!settingsOpen) setControlsVisible(false);
      }}
    >
      <video
        ref={videoRef}
        src={currentSrc}
        autoPlay
        playsInline
        className="h-full w-full bg-black object-contain"
        onClick={() => {
          const video = videoRef.current;
          if (!video) return;
          if (video.paused) void video.play();
          else video.pause();
        }}
        onError={(event) => {
          setFailed(true);
          const mediaError = event.currentTarget.error;
          const details = mediaError
            ? `קוד ${mediaError.code}: ${mediaError.message || "שגיאת מדיה"}`
            : "שגיאת מדיה לא ידועה";
          setPlaybackError(details);
          window.localStorage.setItem("bitv.playbackError", details);
        }}
        onPlay={() => setPlaying(true)}
        onPause={(event) => {
          setPlaying(false);
          void saveProgress(event.currentTarget);
        }}
        onLoadedMetadata={(event) => {
          const video = event.currentTarget;
          setPartDurations((current) => {
            const next = [...current];
            next[partIndex] = video.duration || 0;
            return next;
          });
          setDuration(overallDuration(partDurations, video.duration || 0));
          const target = pendingSeek.current;
          if (target != null) {
            const local = Math.max(0, target - offsetBefore(partIndex));
            if (local > 0 && local < (video.duration || 0) - 1) {
              video.currentTime = local;
            }
            pendingSeek.current = null;
          }
        }}
        onTimeUpdate={(event) => {
          const video = event.currentTarget;
          const position = overallPosition(video);
          setCurrent(position);
          setDuration(overallDuration(partDurations, video.duration || 0));
          if (position - lastSaved.current < 3) return;
          lastSaved.current = position;
          void saveProgress(video);
        }}
        onEnded={(event) => {
          if (partIndex < playlist.length - 1) {
            pendingSeek.current = 0;
            setPartIndex((value) => value + 1);
            return;
          }
          setPlaying(false);
          void saveProgress(event.currentTarget, true);
          onEnded?.();
        }}
        onVolumeChange={(event) => {
          setMuted(event.currentTarget.muted);
          setVolume(event.currentTarget.volume);
        }}
      />

      <div
        className={`pointer-events-none absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-black/35 transition-opacity ${
          controlsVisible || settingsOpen ? "opacity-100" : "opacity-0"
        }`}
      />

      <div
        className={`absolute inset-x-0 top-0 z-20 flex items-center justify-between px-4 py-4 transition-opacity md:px-8 ${
          controlsVisible || settingsOpen ? "opacity-100" : "pointer-events-none opacity-0"
        }`}
      >
        <Link href="/" aria-label="BiTV" className="pointer-events-auto shrink-0">
          <BrandWordmark className="h-7 w-auto" />
        </Link>
        <Link href={backHref} className="text-sm text-white/80 hover:text-white">
          חזרה
        </Link>
      </div>

      <div
        className={`absolute inset-x-0 bottom-0 z-20 px-4 pb-5 pt-10 transition-opacity md:px-8 ${
          controlsVisible || settingsOpen ? "opacity-100" : "pointer-events-none opacity-0"
        }`}
      >
        <div className="mb-3" dir="ltr">
          <input
            type="range"
            min={0}
            max={duration || 0}
            step={0.1}
            value={current}
            onChange={(event) => {
              seekOverall(Number(event.target.value));
            }}
            className="player-range w-full"
            style={{ ["--progress" as string]: `${progress}%` }}
          />
        </div>
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={() => {
              const video = videoRef.current;
              if (!video) return;
              if (video.paused) void video.play();
              else video.pause();
            }}
            className="player-icon"
            aria-label={playing ? "השהה" : "נגן"}
          >
            {playing ? <PauseIcon /> : <PlayIcon />}
          </button>
          <button
            type="button"
            onClick={() => {
              const video = videoRef.current;
              if (!video) return;
              seekOverall(overallPosition(video) - 10);
            }}
            className="player-icon"
            aria-label="אחורה 10 שניות"
          >
            <RewindIcon />
          </button>
          <button
            type="button"
            onClick={() => {
              const video = videoRef.current;
              if (!video) return;
              seekOverall(overallPosition(video) + 10);
            }}
            className="player-icon"
            aria-label="קדימה 10 שניות"
          >
            <ForwardIcon />
          </button>
          <button
            type="button"
            onClick={() => {
              const video = videoRef.current;
              if (!video) return;
              video.muted = !video.muted;
            }}
            className="player-icon"
            aria-label={muted ? "בטל השתקה" : "השתק"}
          >
            {muted || volume === 0 ? <MuteIcon /> : <VolumeIcon />}
          </button>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={muted ? 0 : volume}
            onChange={(event) => {
              const video = videoRef.current;
              if (!video) return;
              const next = Number(event.target.value);
              video.volume = next;
              video.muted = next === 0;
            }}
            className="player-volume hidden w-20 sm:block"
            dir="ltr"
            aria-label="עוצמת שמע"
          />
          <p className="text-sm text-white/80" dir="ltr">
            {formatTime(current)} / {formatTime(duration)}
          </p>
          <div className="ms-auto flex items-center gap-2">
            {mediaType && tmdbId ? (
              <button
                type="button"
                onClick={() => setSettingsOpen((value) => !value)}
                className={`player-icon ${enabled ? "text-white" : "text-white/45"}`}
                aria-label="כתוביות"
              >
                <CaptionsIcon />
              </button>
            ) : null}
            <button
              type="button"
              onClick={() => {
                if (document.fullscreenElement) void document.exitFullscreen();
                else void shellRef.current?.requestFullscreen?.();
              }}
              className="player-icon"
              aria-label={fullscreen ? "יציאה ממסך מלא" : "מסך מלא"}
            >
              {fullscreen ? <ExitFullscreenIcon /> : <FullscreenIcon />}
            </button>
          </div>
        </div>
      </div>

      {settingsOpen && mediaType && tmdbId ? (
        <div className="absolute bottom-24 end-4 z-30 w-[min(92vw,360px)] rounded-md bg-[#181818]/95 p-4 shadow-2xl md:end-8">
          <div className="mb-4 flex items-center justify-between">
            <p className="font-title font-semibold">הגדרות כתוביות</p>
            <button
              type="button"
              onClick={() => setSettingsOpen(false)}
              className="player-icon text-[#b3b3b3]"
              aria-label="סגור"
            >
              <CloseIcon />
            </button>
          </div>
          <SubtitleSettings
            mediaType={mediaType}
            tmdbId={tmdbId}
            season={season}
            episode={episode}
            compact
          />
        </div>
      ) : null}

      {failed ? (
        <div className="absolute inset-x-0 bottom-24 px-6 text-center text-sm text-[#d8d2c8]">
          <p>אי אפשר לנגן את הקובץ בדפדפן.</p>
          {playbackError ? <p className="mt-2 text-xs text-[#b3b3b3]">{playbackError}</p> : null}
        </div>
      ) : null}
      {!failed && subtitleError && enabled && (controlsVisible || settingsOpen) ? (
        <p className="absolute inset-x-0 bottom-24 px-6 text-center text-sm text-[#d8d2c8]">{subtitleError}</p>
      ) : null}
    </div>
  );
}
