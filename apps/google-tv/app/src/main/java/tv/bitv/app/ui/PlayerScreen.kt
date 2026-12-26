package tv.bitv.app.ui

import android.graphics.Color as AndroidColor
import android.net.Uri
import android.view.KeyEvent
import android.view.WindowManager
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.Player
import androidx.media3.common.Timeline
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.CaptionStyleCompat
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import tv.bitv.app.data.Api
import tv.bitv.app.data.Prefs
import tv.bitv.app.data.SourceHit
import tv.bitv.app.data.Subtitles
import java.io.File

private fun windowDurations(player: ExoPlayer): List<Double> {
    val timeline = player.currentTimeline
    if (timeline.isEmpty) return emptyList()
    val window = Timeline.Window()
    return (0 until timeline.windowCount).map { index ->
        timeline.getWindow(index, window)
        if (window.durationMs > 0) window.durationMs / 1000.0 else 0.0
    }
}

private fun overallDuration(player: ExoPlayer): Double {
    val durations = windowDurations(player)
    val total = durations.sum()
    return if (total > 0) total else player.duration.coerceAtLeast(0) / 1000.0
}

private fun overallPosition(player: ExoPlayer): Double {
    val durations = windowDurations(player)
    val before = durations.take(player.currentMediaItemIndex).sum()
    return before + player.currentPosition.coerceAtLeast(0) / 1000.0
}

private fun resumePosition(
    api: Api,
    prefs: Prefs,
    mediaType: String,
    tmdbId: Int,
    season: Int,
    episode: Int,
    startAt: Double,
): Double {
    if (startAt > 5) return startAt
    val local = prefs.watchPosition(mediaType, tmdbId, season, episode)
    val remote = runCatching { api.progress(mediaType, tmdbId, season, episode) }.getOrNull()
    if (remote?.optBoolean("completed") == true) return 0.0
    val remotePosition = remote?.optDouble("position_seconds") ?: 0.0
    return maxOf(local, remotePosition)
}

private fun seekOverall(player: ExoPlayer, targetSeconds: Double) {
    var remaining = (targetSeconds * 1000).toLong().coerceAtLeast(0)
    val timeline = player.currentTimeline
    if (timeline.isEmpty) {
        player.seekTo(remaining)
        return
    }
    val window = Timeline.Window()
    for (index in 0 until timeline.windowCount) {
        timeline.getWindow(index, window)
        val duration = window.durationMs
        if (duration <= 0 || remaining < duration || index == timeline.windowCount - 1) {
            player.seekTo(index, if (duration > 0) remaining.coerceAtMost(duration) else remaining)
            return
        }
        remaining -= duration
    }
}

@Composable
fun PlayerScreen(
    api: Api,
    parts: List<SourceHit>,
    mediaType: String,
    tmdbId: Int,
    season: Int,
    episode: Int,
    startAt: Double = 0.0,
    onBack: () -> Unit,
    onEnded: () -> Unit,
) {
    val context = LocalContext.current
    val activity = context as? android.app.Activity
    val prefs = remember { Prefs(context) }
    var error by remember { mutableStateOf<String?>(null) }
    var subtitleError by remember { mutableStateOf<String?>(null) }
    var failed by remember { mutableStateOf(false) }
    var controlsVisible by remember { mutableStateOf(true) }
    var settingsOpen by remember { mutableStateOf(false) }
    var playing by remember { mutableStateOf(true) }
    var current by remember { mutableStateOf(0.0) }
    var duration by remember { mutableStateOf(0.0) }
    var enabled by remember { mutableStateOf(true) }
    var subtitleRevision by remember { mutableStateOf(0) }
    var rawVtt by remember { mutableStateOf<String?>(null) }
    var prepared by remember { mutableStateOf(false) }
    var lastInteraction by remember { mutableStateOf(System.currentTimeMillis()) }
    var appliedKey by remember { mutableStateOf("") }
    val endedCallback = rememberUpdatedState(onEnded)
    val playFocus = remember { FocusRequester() }
    val player = remember {
        ExoPlayer.Builder(context).build().apply { playWhenReady = true }
    }

    fun reveal() {
        controlsVisible = true
        lastInteraction = System.currentTimeMillis()
    }

    fun reloadPrefs() {
        enabled = prefs.episodeEnabled(mediaType, tmdbId, season, episode)
        subtitleRevision += 1
    }

    DisposableEffect(Unit) {
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose {
            activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            player.release()
        }
    }

    DisposableEffect(player) {
        val listener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                if (playbackState == Player.STATE_ENDED) {
                    val total = overallDuration(player)
                    Thread {
                        runCatching {
                            api.saveProgress(mediaType, tmdbId, season, episode, total, total, true)
                        }
                    }.start()
                    endedCallback.value()
                }
            }

            override fun onIsPlayingChanged(isPlaying: Boolean) {
                playing = isPlaying
                if (!isPlaying) controlsVisible = true
            }

            override fun onPlayerError(errorValue: androidx.media3.common.PlaybackException) {
                failed = true
                controlsVisible = true
            }
        }
        player.addListener(listener)
        onDispose { player.removeListener(listener) }
    }

    LaunchedEffect(parts.joinToString { "${it.sourceKey}:${it.messageId}" }) {
        enabled = prefs.episodeEnabled(mediaType, tmdbId, season, episode)
        val resumeAt = withContext(Dispatchers.IO) {
            resumePosition(api, prefs, mediaType, tmdbId, season, episode, startAt)
        }
        player.setMediaItems(parts.map { MediaItem.fromUri(api.playbackUrl(it)) })
        player.prepare()
        if (resumeAt > 5) seekOverall(player, resumeAt)
        prepared = true
        reveal()
        runCatching { playFocus.requestFocus() }
    }

    LaunchedEffect(subtitleRevision, enabled, prepared) {
        if (!prepared) return@LaunchedEffect
        if (!enabled) {
            rawVtt = null
            subtitleError = null
            return@LaunchedEffect
        }
        val language = prefs.language()
        val text = withContext(Dispatchers.IO) {
            runCatching { api.subtitleText(mediaType, tmdbId, season, episode, language) }.getOrNull()
        }
        if (text.isNullOrBlank()) {
            rawVtt = null
            subtitleError = "לא נמצאו כתוביות לשפה הזו."
        } else {
            rawVtt = Subtitles.normalizeVtt(text, language)
            subtitleError = null
        }
    }

    // Attach the (shifted) subtitle track to every part once durations are known.
    LaunchedEffect(player, rawVtt, enabled, subtitleRevision, prepared) {
        if (!prepared) return@LaunchedEffect
        while (true) {
            val durations = windowDurations(player)
            val ready = durations.size == parts.size && durations.all { it > 0 }
            val language = prefs.language()
            val offset = prefs.playbackOffset(mediaType, tmdbId, season, episode)
            val key = "${rawVtt?.hashCode()}|$enabled|${durations.joinToString()}|$language|$offset|$subtitleRevision"
            if (ready && key != appliedKey) {
                val vtt = rawVtt
                val before = durations.take(player.currentMediaItemIndex).sum()
                val items = parts.mapIndexed { index, source ->
                    val builder = MediaItem.Builder().setUri(api.playbackUrl(source))
                    if (enabled && vtt != null) {
                        val partStart = durations.take(index).sum()
                        val shifted = Subtitles.shiftVtt(vtt, offset, partStart, partStart + durations[index])
                        val file = File(context.cacheDir, "bitv-sub-$index.vtt")
                        file.writeText(shifted)
                        builder.setSubtitleConfigurations(
                            listOf(
                                MediaItem.SubtitleConfiguration.Builder(Uri.fromFile(file))
                                    .setMimeType(MimeTypes.TEXT_VTT)
                                    .setLanguage(language)
                                    .setSelectionFlags(C.SELECTION_FLAG_DEFAULT)
                                    .build(),
                            ),
                        )
                    }
                    builder.build()
                }
                player.setMediaItems(items, player.currentMediaItemIndex, player.currentPosition)
                player.prepare()
                if (!player.playWhenReady) player.pause()
                appliedKey = key
                // keep `before` referenced so the compiler keeps the position math obvious
                if (before < 0) error = null
            }
            if (ready && appliedKey == key) {
                // still poll slowly in case durations arrive late
            }
            delay(700)
            if (ready && appliedKey.startsWith("${rawVtt?.hashCode()}|$enabled|${durations.joinToString()}")) break
        }
    }

    LaunchedEffect(player) {
        while (true) {
            delay(250)
            current = overallPosition(player)
            duration = overallDuration(player)
        }
    }

    LaunchedEffect(player, season, episode) {
        var lastSaved = 0.0
        while (true) {
            delay(1000)
            val total = overallDuration(player)
            val position = overallPosition(player)
            if (position >= 2 && (lastSaved == 0.0 || kotlin.math.abs(position - lastSaved) >= 3)) {
                lastSaved = position
                val completed = total > 0 && (player.playbackState == Player.STATE_ENDED || position / total >= 0.9)
                prefs.saveWatchPosition(mediaType, tmdbId, season, episode, position, completed)
                withContext(Dispatchers.IO) {
                    runCatching {
                        api.saveProgress(mediaType, tmdbId, season, episode, position, total, completed)
                    }
                }
            }
        }
    }

    LaunchedEffect(controlsVisible, settingsOpen, playing, lastInteraction) {
        if (!controlsVisible || settingsOpen || !playing) return@LaunchedEffect
        delay(2600)
        if (System.currentTimeMillis() - lastInteraction >= 2500 && playing && !settingsOpen) {
            controlsVisible = false
        }
    }

    BackHandler {
        if (settingsOpen) settingsOpen = false else onBack()
    }

    val showChrome = controlsVisible || settingsOpen || failed
    val progress = if (duration > 0) (current / duration).toFloat().coerceIn(0f, 1f) else 0f
    val cueSize = 16f * prefs.sizeValue()

    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black)
            .onPreviewKeys(
                settingsOpen = settingsOpen,
                onBack = {
                    if (settingsOpen) settingsOpen = false else onBack()
                },
                onToggle = {
                    reveal()
                    if (player.isPlaying) player.pause() else player.play()
                },
                onSeek = { delta ->
                    reveal()
                    seekOverall(player, overallPosition(player) + delta)
                },
                onUp = {
                    reveal()
                    settingsOpen = true
                },
                onDown = {
                    if (settingsOpen) settingsOpen = false else reveal()
                },
                onAny = { reveal() },
            ),
    ) {
        AndroidView(
            factory = {
                PlayerView(it).apply {
                    this.player = player
                    useController = false
                    keepScreenOn = true
                    isFocusable = false
                    subtitleView?.setApplyEmbeddedStyles(false)
                    subtitleView?.setFixedTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, cueSize)
                    subtitleView?.setStyle(
                        CaptionStyleCompat(
                            AndroidColor.WHITE,
                            AndroidColor.argb(140, 0, 0, 0),
                            AndroidColor.TRANSPARENT,
                            CaptionStyleCompat.EDGE_TYPE_NONE,
                            AndroidColor.TRANSPARENT,
                            null,
                        ),
                    )
                    subtitleView?.setBottomPaddingFraction(0.12f)
                }
            },
            update = { view ->
                view.subtitleView?.setFixedTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, cueSize)
            },
            modifier = Modifier.fillMaxSize(),
        )

        Box(
            Modifier
                .fillMaxSize()
                .alpha(if (showChrome) 1f else 0f)
                .background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.35f), Color.Transparent, Color.Black.copy(alpha = 0.8f)))),
        )

        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .alpha(if (showChrome) 1f else 0f)
                .padding(horizontal = 32.dp, vertical = 22.dp),
        ) {
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                Canvas(Modifier.fillMaxWidth().height(18.dp)) {
                    val y = size.height / 2
                    val stroke = 5.dp.toPx()
                    drawLine(Color.White.copy(alpha = 0.28f), Offset(0f, y), Offset(size.width, y), stroke, StrokeCap.Round)
                    drawLine(Accent, Offset(0f, y), Offset(size.width * progress, y), stroke, StrokeCap.Round)
                    drawCircle(Accent, 8.dp.toPx(), Offset(size.width * progress, y))
                }
            }
            Row(
                Modifier.fillMaxWidth().padding(top = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                PlayerIcon(if (playing) "❚❚" else "▶", focusRequester = playFocus) {
                    reveal()
                    if (player.isPlaying) player.pause() else player.play()
                }
                PlayerIcon("↺10") {
                    reveal()
                    seekOverall(player, overallPosition(player) - 10.0)
                }
                PlayerIcon("↻10") {
                    reveal()
                    seekOverall(player, overallPosition(player) + 10.0)
                }
                Text(
                    "${formatTime(current)} / ${if (duration > 0) formatTime(duration) else "--:--"}",
                    color = Color.White.copy(alpha = 0.85f),
                    fontSize = 14.sp,
                    modifier = Modifier.padding(start = 8.dp),
                )
                Spacer(Modifier.weight(1f))
                PlayerIcon("CC", dim = !enabled) {
                    reveal()
                    settingsOpen = !settingsOpen
                }
            }
        }

        Row(
            Modifier
                .align(Alignment.TopCenter)
                .fillMaxWidth()
                .alpha(if (showChrome) 1f else 0f)
                .padding(horizontal = 32.dp, vertical = 20.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            BrandWordmark(height = 28.dp)
            Spacer(Modifier.weight(1f))
            FocusSurface(onClick = onBack) {
                Text("חזרה", color = Color.White.copy(alpha = 0.85f), fontSize = 15.sp, modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp))
            }
        }

        if (settingsOpen) {
            Column(
                Modifier
                    .align(Alignment.BottomEnd)
                    .padding(end = 32.dp, bottom = 108.dp)
                    .widthIn(max = 460.dp)
                    .height(420.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(Elevated.copy(alpha = 0.96f))
                    .padding(16.dp)
                    .verticalScroll(rememberScrollState()),
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("הגדרות כתוביות", color = Color.White, fontWeight = FontWeight.SemiBold, fontFamily = Almoni, modifier = Modifier.weight(1f))
                    FocusSurface(onClick = { settingsOpen = false }) {
                        Text("סגור", color = Muted, modifier = Modifier.padding(6.dp))
                    }
                }
                Spacer(Modifier.height(12.dp))
                SubtitleSettings(
                    api = api,
                    mediaType = mediaType,
                    tmdbId = tmdbId,
                    season = season,
                    episode = episode,
                    compact = true,
                    onChanged = { reloadPrefs() },
                )
            }
        }

        if (failed) {
            Text("אי אפשר לנגן את הקובץ.", color = Color(0xFFD8D2C8), fontSize = 14.sp, modifier = Modifier.align(Alignment.Center))
        } else if (subtitleError != null && enabled && showChrome) {
            Text(
                subtitleError!!,
                color = Color(0xFFD8D2C8),
                fontSize = 14.sp,
                modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 110.dp),
            )
        }
    }
}

@Composable
private fun PlayerIcon(
    label: String,
    focusRequester: FocusRequester? = null,
    dim: Boolean = false,
    onClick: () -> Unit,
) {
    FocusSurface(focusRequester = focusRequester, onClick = onClick) {
        Text(
            label,
            color = if (dim) Color.White.copy(alpha = 0.45f) else Color.White,
            fontSize = 16.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
        )
    }
}

private fun Modifier.onPreviewKeys(
    settingsOpen: Boolean,
    onBack: () -> Unit,
    onToggle: () -> Unit,
    onSeek: (Double) -> Unit,
    onUp: () -> Unit,
    onDown: () -> Unit,
    onAny: () -> Unit,
): Modifier = this.then(
    onPreviewKeyEvent { event ->
        if (event.nativeKeyEvent.action != KeyEvent.ACTION_DOWN) return@onPreviewKeyEvent false
        when (event.nativeKeyEvent.keyCode) {
            KeyEvent.KEYCODE_BACK -> {
                onBack(); true
            }
            KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE -> {
                if (settingsOpen) false else {
                    onToggle(); true
                }
            }
            KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> {
                if (settingsOpen) false else {
                    // RTL remote: right still means forward, matching the web player.
                    onSeek(10.0); true
                }
            }
            KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_MEDIA_REWIND -> {
                if (settingsOpen) false else {
                    onSeek(-10.0); true
                }
            }
            KeyEvent.KEYCODE_DPAD_UP -> {
                if (settingsOpen) false else {
                    onUp(); true
                }
            }
            KeyEvent.KEYCODE_DPAD_DOWN -> {
                onDown(); settingsOpen
            }
            else -> {
                onAny(); false
            }
        }
    },
)
