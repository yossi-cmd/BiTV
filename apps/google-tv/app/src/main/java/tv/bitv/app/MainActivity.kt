package tv.bitv.app

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tv.bitv.app.data.Api
import tv.bitv.app.data.Prefs
import tv.bitv.app.data.SourceHit
import tv.bitv.app.ui.Bg
import tv.bitv.app.ui.BiTvTheme
import tv.bitv.app.ui.BrandSplash
import tv.bitv.app.ui.HomeScreen
import tv.bitv.app.ui.PersonScreen
import tv.bitv.app.ui.PlayerScreen
import tv.bitv.app.ui.SearchScreen
import tv.bitv.app.ui.SeasonScreen
import tv.bitv.app.ui.SetupScreen
import tv.bitv.app.ui.TitleScreen

sealed class Screen {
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
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val prefs = Prefs(this)
        setContent {
            BiTvTheme {
                var serverUrl by remember { mutableStateOf(prefs.serverUrl) }
                var screen by remember { mutableStateOf<Screen>(if (serverUrl.isBlank()) Screen.Setup else Screen.Home) }
                var showSplash by remember { mutableStateOf(true) }
                val api = remember(serverUrl) { if (serverUrl.isBlank()) null else Api(serverUrl) }
                val scope = rememberCoroutineScope()
                val goHome = { screen = Screen.Home }
                val goSearch = { screen = Screen.Search }
                val goSetup = { screen = Screen.Setup }

                if (screen != Screen.Home && screen != Screen.Setup && screen !is Screen.Player) {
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
                        Screen.Setup -> SetupScreen(
                            initialUrl = serverUrl.ifBlank { "http://192.168.1.123:8090" },
                            onConnected = { url ->
                                prefs.serverUrl = url
                                serverUrl = url
                                screen = Screen.Home
                            },
                        )
                        Screen.Home -> api?.let {
                            HomeScreen(
                                api = it,
                                onOpen = { card -> screen = Screen.Title(card.mediaType, card.tmdbId) },
                                onContinue = { card ->
                                    scope.launch {
                                        val parts = withContext(Dispatchers.IO) {
                                            runCatching {
                                                if (card.mediaType == "tv") {
                                                    it.sources("tv", card.tmdbId, card.season, card.episode).playParts()
                                                } else {
                                                    it.sources("movie", card.tmdbId).playParts()
                                                }
                                            }.getOrDefault(emptyList())
                                        }
                                        screen = if (parts.isNotEmpty()) {
                                            Screen.Player(
                                                parts,
                                                card.mediaType,
                                                card.tmdbId,
                                                card.season,
                                                card.episode,
                                                card.positionSeconds,
                                            )
                                        } else {
                                            Screen.Title(card.mediaType, card.tmdbId)
                                        }
                                    }
                                },
                                onSearch = goSearch,
                                onSetup = goSetup,
                                onHome = goHome,
                            )
                        }
                        Screen.Search -> api?.let {
                            SearchScreen(
                                api = it,
                                onOpen = { card -> screen = Screen.Title(card.mediaType, card.tmdbId) },
                                onBack = goHome,
                                onHome = goHome,
                                onSetup = goSetup,
                            )
                        }
                        is Screen.Title -> api?.let {
                            TitleScreen(
                                api = it,
                                mediaType = current.mediaType,
                                tmdbId = current.tmdbId,
                                onSeason = { season -> screen = Screen.Season(current.tmdbId, season) },
                                onPlay = { parts, season, episode ->
                                    screen = Screen.Player(parts, current.mediaType, current.tmdbId, season, episode)
                                },
                                onPerson = { personId -> screen = Screen.Person(personId, current) },
                                onBack = goHome,
                                onHome = goHome,
                                onSearch = goSearch,
                                onSetup = goSetup,
                            )
                        }
                        is Screen.Season -> api?.let {
                            SeasonScreen(
                                api = it,
                                tmdbId = current.tmdbId,
                                season = current.season,
                                onPlay = { parts, episode ->
                                    screen = Screen.Player(parts, "tv", current.tmdbId, current.season, episode)
                                },
                                onSeason = { next -> screen = Screen.Season(current.tmdbId, next) },
                                onBack = { screen = Screen.Title("tv", current.tmdbId) },
                                onHome = goHome,
                                onSearch = goSearch,
                                onSetup = goSetup,
                            )
                        }
                        is Screen.Person -> api?.let {
                            PersonScreen(
                                api = it,
                                personId = current.personId,
                                onOpen = { card -> screen = Screen.Title(card.mediaType, card.tmdbId) },
                                onBack = { screen = current.from },
                                onHome = goHome,
                                onSearch = goSearch,
                                onSetup = goSetup,
                            )
                        }
                        is Screen.Player -> api?.let {
                            PlayerScreen(
                                api = it,
                                parts = current.parts,
                                mediaType = current.mediaType,
                                tmdbId = current.tmdbId,
                                season = current.season,
                                episode = current.episode,
                                startAt = current.startAt,
                                onBack = {
                                    screen = if (current.mediaType == "tv") {
                                        Screen.Season(current.tmdbId, current.season)
                                    } else {
                                        Screen.Title("movie", current.tmdbId)
                                    }
                                },
                                onEnded = {
                                    scope.launch {
                                        withContext(Dispatchers.IO) {
                                            runCatching {
                                                it.saveProgress(
                                                    current.mediaType,
                                                    current.tmdbId,
                                                    current.season,
                                                    current.episode,
                                                    1.0,
                                                    1.0,
                                                    true,
                                                )
                                            }
                                        }
                                        if (current.mediaType != "tv") {
                                            screen = Screen.Title("movie", current.tmdbId)
                                            return@launch
                                        }
                                        val next = withContext(Dispatchers.IO) {
                                            runCatching { it.followingEpisode(current.tmdbId, current.season, current.episode) }.getOrNull()
                                        }
                                        if (next == null || next.seriesCompleted || (next.season == current.season && next.episode == current.episode)) {
                                            screen = Screen.Season(current.tmdbId, current.season)
                                            return@launch
                                        }
                                        val nextParts = withContext(Dispatchers.IO) {
                                            runCatching { it.sources("tv", current.tmdbId, next.season, next.episode).playParts() }.getOrDefault(emptyList())
                                        }
                                        screen = if (nextParts.isNotEmpty()) {
                                            Screen.Player(nextParts, "tv", current.tmdbId, next.season, next.episode)
                                        } else {
                                            Screen.Season(current.tmdbId, next.season)
                                        }
                                    }
                                },
                            )
                        }
                    }
                    if (showSplash) {
                        BrandSplash(onFinished = { showSplash = false })
                    }
                }
            }
        }
    }
}
