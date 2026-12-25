package tv.bitv.phone

import android.os.Bundle
import androidx.activity.ComponentActivity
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
import androidx.compose.foundation.layout.padding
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
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            BiTvTheme {
                val session = remember { ViewModelProvider(this@MainActivity)[SessionState::class.java] }
                var screen by session::screen
                var bootError by session::bootError
                val api = remember { Api(BitvApp.BASE_URL) }
                val scope = rememberCoroutineScope()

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
                            Text(bootError ?: "מפעיל את BiTV...", color = if (bootError != null) ErrorText else Muted, modifier = Modifier.padding(24.dp))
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
                        Row(
                            Modifier
                                .align(Alignment.BottomCenter)
                                .fillMaxWidth()
                                .background(Color(0xF2141414))
                                .padding(horizontal = 12.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.SpaceEvenly,
                        ) {
                            SecondaryButton("בית", selected = screen == Screen.Home) { screen = Screen.Home }
                            SecondaryButton("חיפוש", selected = screen == Screen.Search) { screen = Screen.Search }
                            SecondaryButton("הגדרות", selected = screen == Screen.Setup) { screen = Screen.Setup }
                        }
                    }

                    if (!session.splashFinished) {
                        BrandSplash(onFinished = { session.splashFinished = true })
                    }
                }
            }
        }
    }
}
