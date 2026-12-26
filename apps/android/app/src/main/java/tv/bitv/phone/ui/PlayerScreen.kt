package tv.bitv.phone.ui

import android.graphics.Color as AndroidColor
import android.net.Uri
import android.view.WindowManager
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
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
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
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
import tv.bitv.phone.SessionState
import tv.bitv.phone.data.Api
import tv.bitv.phone.data.Prefs
import tv.bitv.phone.data.SourceHit
import tv.bitv.phone.data.Subtitles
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
    val total = windowDurations(player).sum()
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
    session: SessionState,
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
    var buffering by remember { mutableStateOf(true) }
    var seekHint by remember { mutableStateOf<String?>(null) }
    var failureDetails by remember { mutableStateOf<String?>(null) }
    val endedCallback = rememberUpdatedState(onEnded)
    val playbackKey = parts.joinToString { "${it.sourceKey}:${it.messageId}" }
    val player = remember { session.player(context) }

    fun reveal() {
        controlsVisible = true
        lastInteraction = System.currentTimeMillis()
    }

    DisposableEffect(Unit) {
        activity?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        onDispose {
            activity?.window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            if (activity?.isChangingConfigurations != true) {
                val position = overallPosition(player)
                val total = overallDuration(player)
                if (position >= 2) {
                    val completed = total > 0 && position / total >= 0.9
                    prefs.saveWatchPosition(mediaType, tmdbId, season, episode, position, completed)
                    Thread {
                        runCatching { api.saveProgress(mediaType, tmdbId, season, episode, position, total, completed) }
                    }.start()
                }
                session.releasePlayer()
            }
        }
    }

    DisposableEffect(player) {
        val listener = object : Player.Listener {
            override fun onPlaybackStateChanged(playbackState: Int) {
                buffering = playbackState == Player.STATE_BUFFERING || playbackState == Player.STATE_IDLE
                if (playbackState == Player.STATE_ENDED) {
                    val total = overallDuration(player)
                    Thread {
                        runCatching { api.saveProgress(mediaType, tmdbId, season, episode, total, total, true) }
                    }.start()
                    endedCallback.value()
                }
            }

            override fun onIsPlayingChanged(isPlaying: Boolean) {
                playing = isPlaying
                if (isPlaying) buffering = false
                if (!isPlaying) controlsVisible = true
            }

            override fun onPlayerError(errorValue: androidx.media3.common.PlaybackException) {
                failed = true
                controlsVisible = true
                val causes = generateSequence(errorValue as Throwable?) { it.cause }
                    .joinToString("\n") { "${it.javaClass.simpleName}: ${it.message.orEmpty()}" }
                val url = parts.firstOrNull()?.let { api.playbackUrl(it) }.orEmpty()
                Thread {
                    val probe = runCatching { api.probePlayback(url) }.getOrElse { it.message ?: "probe failed" }
                    val serverLog = api.playbackLog().trim()
                    val details = buildString {
                        appendLine(errorValue.errorCodeName)
                        appendLine(causes)
                        appendLine("url=$url")
                        appendLine(probe)
                        if (serverLog.isNotBlank()) append(serverLog.takeLast(1500))
                    }.trim()
                    prefs.savePlaybackError(details)
                    android.os.Handler(android.os.Looper.getMainLooper()).post {
                        failureDetails = details
                    }
                }.start()
            }
        }
        player.addListener(listener)
        onDispose { player.removeListener(listener) }
    }

    LaunchedEffect(playbackKey) {
        enabled = prefs.episodeEnabled(mediaType, tmdbId, season, episode)
        if (session.playbackAlreadyLoaded(playbackKey)) {
            prepared = true
            playing = player.isPlaying
            buffering = player.playbackState == Player.STATE_BUFFERING
            current = overallPosition(player)
            duration = overallDuration(player)
            return@LaunchedEffect
        }
        val resumeAt = withContext(Dispatchers.IO) {
            resumePosition(api, prefs, mediaType, tmdbId, season, episode, startAt)
        }
        player.setMediaItems(parts.map { MediaItem.fromUri(api.playbackUrl(it)) })
        player.prepare()
        if (resumeAt > 5) seekOverall(player, resumeAt)
        player.play()
        session.markPlayback(playbackKey)
        prepared = true
        reveal()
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
                val resume = player.playWhenReady
                player.setMediaItems(items, player.currentMediaItemIndex, player.currentPosition)
                player.prepare()
                player.playWhenReady = resume
                if (resume) player.play() else player.pause()
                appliedKey = key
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
            if (position >= 2 && (lastSaved == 0.0 || position - lastSaved >= 3 || lastSaved - position >= 3)) {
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

    LaunchedEffect(seekHint) {
        if (seekHint == null) return@LaunchedEffect
        delay(650)
        seekHint = null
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
            .background(Color.Black),
    ) {
        AndroidView(
            factory = {
                PlayerView(it).apply {
                    this.player = player
                    useController = false
                    keepScreenOn = true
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
                if (view.player !== player) view.player = player
                view.subtitleView?.setFixedTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, cueSize)
            },
            onRelease = { view -> view.player = null },
            modifier = Modifier.fillMaxSize(),
        )

        Box(
            Modifier
                .fillMaxSize()
                .pointerInput(settingsOpen) {
                    detectTapGestures(
                        onDoubleTap = { offset ->
                            if (settingsOpen) return@detectTapGestures
                            val delta = if (offset.x < size.width / 2f) -10.0 else 10.0
                            seekOverall(player, overallPosition(player) + delta)
                            seekHint = if (delta < 0) "10-" else "10+"
                            reveal()
                        },
                        onTap = {
                            if (settingsOpen) settingsOpen = false
                            else if (controlsVisible) controlsVisible = false
                            else reveal()
                        },
                    )
                }
                .alpha(if (showChrome) 1f else 0f)
                .background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.35f), Color.Transparent, Color.Black.copy(alpha = 0.8f)))),
        )

        Column(
            Modifier
                .align(Alignment.BottomCenter)
                .fillMaxWidth()
                .alpha(if (showChrome) 1f else 0f)
                .padding(horizontal = 16.dp, vertical = 18.dp),
        ) {
            Canvas(Modifier.fillMaxWidth().height(18.dp).pointerInput(duration) {
                detectTapGestures { offset ->
                    if (duration > 0) {
                        reveal()
                        seekOverall(player, duration * (offset.x / size.width).coerceIn(0f, 1f))
                    }
                }
            }) {
                val y = size.height / 2
                val stroke = 5.dp.toPx()
                drawLine(Color.White.copy(alpha = 0.28f), androidx.compose.ui.geometry.Offset(0f, y), androidx.compose.ui.geometry.Offset(size.width, y), stroke, StrokeCap.Round)
                drawLine(Accent, androidx.compose.ui.geometry.Offset(0f, y), androidx.compose.ui.geometry.Offset(size.width * progress, y), stroke, StrokeCap.Round)
            }
            Row(
                Modifier.fillMaxWidth().padding(top = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "${formatTime(current)} / ${if (duration > 0) formatTime(duration) else "--:--"}",
                    color = Color.White.copy(alpha = 0.85f),
                    fontSize = 13.sp,
                )
                Spacer(Modifier.weight(1f))
                SecondaryButton("CC") {
                    reveal()
                    settingsOpen = !settingsOpen
                }
            }
        }

        if (showChrome && !buffering) {
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                Row(
                    Modifier.align(Alignment.Center),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(28.dp),
                ) {
                    PlayerRoundButton("↺10") {
                        reveal()
                        seekOverall(player, overallPosition(player) - 10.0)
                    }
                    PlayerRoundButton(if (playing) "השהה" else "נגן", large = true) {
                        reveal()
                        if (player.isPlaying) player.pause() else player.play()
                    }
                    PlayerRoundButton("↻10") {
                        reveal()
                        seekOverall(player, overallPosition(player) + 10.0)
                    }
                }
            }
        }

        if (buffering && !failed) {
            LoadingWheel(Modifier.align(Alignment.Center))
        }

        seekHint?.let { hint ->
            CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
                Box(Modifier.fillMaxSize()) {
                    Text(
                        hint,
                        color = Color.White,
                        fontSize = 22.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier
                            .align(if (hint.endsWith("-")) Alignment.CenterStart else Alignment.CenterEnd)
                            .padding(horizontal = 36.dp),
                    )
                }
            }
        }

        Row(
            Modifier
                .align(Alignment.TopCenter)
                .fillMaxWidth()
                .alpha(if (showChrome) 1f else 0f)
                .padding(horizontal = 16.dp, vertical = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            BrandWordmark()
            Spacer(Modifier.weight(1f))
            SecondaryButton("חזרה", onClick = onBack)
        }

        if (settingsOpen) {
            Column(
                Modifier
                    .align(Alignment.BottomCenter)
                    .padding(12.dp)
                    .fillMaxWidth()
                    .height(360.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(Elevated.copy(alpha = 0.96f))
                    .padding(14.dp)
                    .verticalScroll(rememberScrollState()),
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Text("הגדרות כתוביות", color = Color.White, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    SecondaryButton("סגור") { settingsOpen = false }
                }
                SubtitleSettings(
                    api = api,
                    mediaType = mediaType,
                    tmdbId = tmdbId,
                    season = season,
                    episode = episode,
                    compact = true,
                    onChanged = {
                        enabled = prefs.episodeEnabled(mediaType, tmdbId, season, episode)
                        subtitleRevision += 1
                    },
                )
            }
        }

        if (failed) {
            Column(
                Modifier
                    .align(Alignment.Center)
                    .padding(horizontal = 28.dp)
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState()),
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text("אי אפשר לנגן את הקובץ.", color = Color(0xFFD8D2C8), fontSize = 14.sp)
                failureDetails?.let { details ->
                    Text(
                        details,
                        color = Color(0xFFB3B3B3),
                        fontSize = 12.sp,
                        modifier = Modifier.padding(top = 10.dp),
                    )
                    SecondaryButton("העתק פרטי שגיאה", modifier = Modifier.padding(top = 10.dp)) {
                        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                        clipboard.setPrimaryClip(android.content.ClipData.newPlainText("bitv-playback", details))
                    }
                }
            }
        } else if (subtitleError != null && enabled && showChrome) {
            Text(subtitleError!!, color = Color(0xFFD8D2C8), fontSize = 14.sp, modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 110.dp))
        }
    }
}

@Composable
private fun PlayerRoundButton(label: String, large: Boolean = false, onClick: () -> Unit) {
    val size = if (large) 78.dp else 58.dp
    Box(
        Modifier
            .size(size)
            .clip(CircleShape)
            .background(Color.Black.copy(alpha = 0.5f))
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(label, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = if (large) 16.sp else 14.sp)
    }
}
