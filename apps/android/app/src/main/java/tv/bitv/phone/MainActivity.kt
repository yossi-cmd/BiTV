package tv.bitv.phone

import android.content.pm.ActivityInfo
import android.content.res.Configuration
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.lifecycle.ViewModelProvider
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tv.bitv.phone.data.Api
import tv.bitv.phone.data.SourceHit
import tv.bitv.phone.ui.Bg
import tv.bitv.phone.ui.BiTvTheme
import tv.bitv.phone.ui.BrandSplash
import tv.bitv.phone.ui.ErrorText
import tv.bitv.phone.ui.HomeScreen
import tv.bitv.phone.ui.Muted
import tv.bitv.phone.ui.PersonScreen
import tv.bitv.phone.ui.PlayerScreen
import tv.bitv.phone.ui.SearchScreen
import tv.bitv.phone.ui.SeasonScreen
import tv.bitv.phone.ui.SecondaryButton
import tv.bitv.phone.ui.SetupScreen
import tv.bitv.phone.ui.TitleScreen

sealed class Screen {
    data object Boot : Screen()
    data object Setup : Screen()
    data object Home : Screen()
    data object Search : Screen()
    data class Title(val mediaType: String, val tmdbId: Int) : Screen()
    data class Season(val tmdbId: Int, val season: Int) : Screen()
    data class Person(val personId: Int, val from: Screen) : Screen()
    data class Player(
        val parts: List<SourceHit>,
        val mediaType: String,
        val tmdbId: Int,
        val season: Int,
        val episode: Int,
        val startAt: Double = 0.0,
    ) : Screen()
}

class MainActivity : ComponentActivity() {
    private var playbackWindow = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        applyWindowMode(playback = false)
        setContent {
            BiTvTheme {
                val session = remember { ViewModelProvider(this@MainActivity)[SessionState::class.java] }
                var screen by session::screen
                var bootError by session::bootError
                val api = remember { Api(BitvApp.BASE_URL) }
                val scope = rememberCoroutineScope()

                LaunchedEffect(screen) {
                    applyWindowMode(playback = screen is Screen.Player)
                }

                LaunchedEffect(Unit) {
                    if (session.booted && screen != Screen.Boot) return@LaunchedEffect
                    val ok = withContext(Dispatchers.IO) { BitvApp.awaitReady() }
                    if (!ok) {
                        bootError = BitvApp.bootError ?: "האפליקציה לא הצליחה לעלות."
                        screen = Screen.Boot
                        return@LaunchedEffect
                    }
                    if (session.booted && screen != Screen.Boot) return@LaunchedEffect
                    val setup = withContext(Dispatchers.IO) { runCatching { api.setup() }.getOrNull() }
                    screen = if (setup?.canWatch == true) Screen.Home else Screen.Setup
                    session.booted = true
                }

                if (screen != Screen.Home && screen != Screen.Setup && screen != Screen.Boot && screen !is Screen.Player) {
                    BackHandler {
                        screen = when (val current = screen) {
                            Screen.Search -> Screen.Home
                            is Screen.Title -> Screen.Home
                            is Screen.Season -> Screen.Title("tv", current.tmdbId)
                            is Screen.Person -> current.from
                            else -> Screen.Home
                        }
                    }
                }

                Box(Modifier.fillMaxSize().background(Bg)) {
                    when (val current = screen) {
                        Screen.Boot -> Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                            if (bootError != null) {
                                Text(bootError!!, color = ErrorText, modifier = Modifier.padding(24.dp))
                            } else {
                                tv.bitv.phone.ui.LoadingWheel()
                            }
                        }
                        Screen.Setup -> SetupScreen(api = api, onReady = { screen = Screen.Home })
                        Screen.Home -> HomeScreen(
                            api = api,
                            onOpen = { card -> screen = Screen.Title(card.mediaType, card.tmdbId) },
                            onContinue = { card ->
                                scope.launch {
                                    val parts = withContext(Dispatchers.IO) {
                                        runCatching {
                                            if (card.mediaType == "tv") {
                                                api.sources("tv", card.tmdbId, card.season, card.episode).playParts()
                                            } else {
                                                api.sources("movie", card.tmdbId).playParts()
                                            }
                                        }.getOrDefault(emptyList())
                                    }
                                    screen = if (parts.isNotEmpty()) {
                                        Screen.Player(parts, card.mediaType, card.tmdbId, card.season, card.episode, card.positionSeconds)
                                    } else {
                                        Screen.Title(card.mediaType, card.tmdbId)
                                    }
                                }
                            },
                        )
                        Screen.Search -> SearchScreen(
                            api = api,
                            onOpen = { card -> screen = Screen.Title(card.mediaType, card.tmdbId) },
                            onBack = { screen = Screen.Home },
                        )
                        is Screen.Title -> TitleScreen(
                            api = api,
                            mediaType = current.mediaType,
                            tmdbId = current.tmdbId,
                            onSeason = { season -> screen = Screen.Season(current.tmdbId, season) },
                            onPlay = { parts, season, episode ->
                                screen = Screen.Player(parts, current.mediaType, current.tmdbId, season, episode)
                            },
                            onPerson = { personId -> screen = Screen.Person(personId, current) },
                            onBack = { screen = Screen.Home },
                        )
                        is Screen.Season -> SeasonScreen(
                            api = api,
                            tmdbId = current.tmdbId,
                            season = current.season,
                            onPlay = { parts, episode ->
                                screen = Screen.Player(parts, "tv", current.tmdbId, current.season, episode)
                            },
                            onSeason = { next -> screen = Screen.Season(current.tmdbId, next) },
                            onBack = { screen = Screen.Title("tv", current.tmdbId) },
                        )
                        is Screen.Person -> PersonScreen(
                            api = api,
                            personId = current.personId,
                            onOpen = { card -> screen = Screen.Title(card.mediaType, card.tmdbId) },
                            onBack = { screen = current.from },
                        )
                        is Screen.Player -> PlayerScreen(
                            api = api,
                            session = session,
                            parts = current.parts,
                            mediaType = current.mediaType,
                            tmdbId = current.tmdbId,
                            season = current.season,
                            episode = current.episode,
                            startAt = current.startAt,
                            onBack = {
                                session.releasePlayer()
                                screen = if (current.mediaType == "tv") Screen.Season(current.tmdbId, current.season) else Screen.Title("movie", current.tmdbId)
                            },
                            onEnded = {
                                scope.launch {
                                    withContext(Dispatchers.IO) {
                                        runCatching {
                                            api.saveProgress(current.mediaType, current.tmdbId, current.season, current.episode, 1.0, 1.0, true)
                                        }
                                    }
                                    if (current.mediaType != "tv") {
                                        session.releasePlayer()
                                        screen = Screen.Title("movie", current.tmdbId)
                                        return@launch
                                    }
                                    val next = withContext(Dispatchers.IO) {
                                        runCatching { api.followingEpisode(current.tmdbId, current.season, current.episode) }.getOrNull()
                                    }
                                    if (next == null || next.seriesCompleted || (next.season == current.season && next.episode == current.episode)) {
                                        session.releasePlayer()
                                        screen = Screen.Season(current.tmdbId, current.season)
                                        return@launch
                                    }
                                    val nextParts = withContext(Dispatchers.IO) {
                                        runCatching { api.sources("tv", current.tmdbId, next.season, next.episode).playParts() }.getOrDefault(emptyList())
                                    }
                                    screen = if (nextParts.isNotEmpty()) {
                                        session.releasePlayer()
                                        Screen.Player(nextParts, "tv", current.tmdbId, next.season, next.episode)
                                    } else {
                                        session.releasePlayer()
                                        Screen.Season(current.tmdbId, next.season)
                                    }
                                }
                            },
                        )
                    }

                    if (screen != Screen.Boot && screen !is Screen.Player) {
                        Box(
                            Modifier
                                .align(Alignment.BottomCenter)
                                .fillMaxWidth()
                                .height(112.dp)
                                .background(
                                    androidx.compose.ui.graphics.Brush.verticalGradient(
                                        listOf(Color.Transparent, Color.Black),
                                    ),
                                ),
                        ) {
                        Row(
                            Modifier
                                .align(Alignment.BottomCenter)
                                .fillMaxWidth()
                                .padding(horizontal = 28.dp, vertical = 14.dp),
                            horizontalArrangement = Arrangement.SpaceEvenly,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            BottomNavIcon(
                                selected = screen == Screen.Home,
                                label = "בית",
                                onClick = { screen = Screen.Home },
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.Home,
                                    contentDescription = "בית",
                                    tint = if (screen == Screen.Home) Color.White else Color.White.copy(alpha = 0.62f),
                                )
                            }
                            BottomNavIcon(
                                selected = screen == Screen.Search,
                                label = "חיפוש",
                                onClick = { screen = Screen.Search },
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.Search,
                                    contentDescription = "חיפוש",
                                    tint = if (screen == Screen.Search) Color.White else Color.White.copy(alpha = 0.62f),
                                )
                            }
                            BottomNavIcon(
                                selected = screen == Screen.Setup,
                                label = "הגדרות",
                                onClick = { screen = Screen.Setup },
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.Settings,
                                    contentDescription = "הגדרות",
                                    tint = if (screen == Screen.Setup) Color.White else Color.White.copy(alpha = 0.62f),
                                )
                            }
                        }
                        }
                    }

                    if (!session.splashFinished) {
                        BrandSplash(onFinished = { session.splashFinished = true })
                    }
                }
            }
        }
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) applyWindowMode(playbackWindow)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        applyWindowMode(playbackWindow)
    }

    private fun applyWindowMode(playback: Boolean) {
        playbackWindow = playback
        requestedOrientation = if (playback) {
            ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        } else {
            ActivityInfo.SCREEN_ORIENTATION_PORTRAIT
        }
        WindowCompat.setDecorFitsSystemWindows(window, !playback)
        val controller = WindowCompat.getInsetsController(window, window.decorView)
        if (playback) {
            controller.hide(WindowInsetsCompat.Type.systemBars())
            controller.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            if (Build.VERSION.SDK_INT >= 28) {
                window.attributes = window.attributes.apply {
                    layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
                }
            }
        } else {
            controller.show(WindowInsetsCompat.Type.systemBars())
            if (Build.VERSION.SDK_INT >= 28) {
                window.attributes = window.attributes.apply {
                    layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_DEFAULT
                }
            }
        }
    }
}

@androidx.compose.runtime.Composable
private fun BottomNavIcon(
    selected: Boolean,
    label: String,
    onClick: () -> Unit,
    icon: @androidx.compose.runtime.Composable () -> Unit,
) {
    tv.bitv.phone.ui.TouchSurface(onClick = onClick) {
        androidx.compose.foundation.layout.Box(
            Modifier.size(48.dp),
            contentAlignment = Alignment.Center,
        ) {
            icon()
        }
    }
}
