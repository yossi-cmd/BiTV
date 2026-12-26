package tv.bitv.phone.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tv.bitv.phone.data.Api
import tv.bitv.phone.data.HomeData
import tv.bitv.phone.data.PersonDetails
import tv.bitv.phone.data.SeasonDetails
import tv.bitv.phone.data.SourceHit
import tv.bitv.phone.data.TitleCard
import tv.bitv.phone.data.TitleDetails

@Composable
fun HomeScreen(
    api: Api,
    onOpen: (TitleCard) -> Unit,
    onContinue: (TitleCard) -> Unit,
) {
    var data by remember { mutableStateOf<HomeData?>(null) }
    var continueItems by remember { mutableStateOf<List<TitleCard>>(emptyList()) }
    var error by remember { mutableStateOf<String?>(null) }
    val heroHeight = (LocalConfiguration.current.screenHeightDp * 0.48f).dp
    LaunchedEffect(api) {
        withContext(Dispatchers.IO) {
            data = runCatching { api.home() }.getOrElse { error = it.message ?: "לא הצלחנו לטעון את דף הבית."; null }
            continueItems = runCatching { api.continueWatching() }.getOrDefault(emptyList())
        }
    }
    if (error != null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text(error!!, color = ErrorText, modifier = Modifier.padding(24.dp)) }
        return
    }
    val home = data ?: run {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { LoadingWheel() }
        return
    }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 104.dp)) {
        val hero = home.hero
        if (hero != null) {
            item {
                Box(Modifier.fillMaxWidth().height(heroHeight)) {
                    AsyncImage(hero.backdropUrl, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                    HeroGradients()
                    Column(
                        Modifier.align(Alignment.BottomStart).fillMaxWidth().padding(PagePadding),
                    ) {
                        Text(hero.title, color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.Black)
                        Text(
                            hero.overview.orEmpty(),
                            color = Soft,
                            fontSize = 14.sp,
                            maxLines = 3,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.padding(top = 8.dp),
                        )
                        PrimaryButton("צפה", modifier = Modifier.padding(top = 14.dp)) { onOpen(hero) }
                    }
                }
            }
        }
        if (continueItems.isNotEmpty()) {
            item { MediaRow("המשך צפייה", continueItems, onContinue) }
        }
        items(home.rows, key = { it.id }) { row ->
            MediaRow(row.title, row.items, onOpen)
        }
    }
}

@Composable
fun SearchScreen(api: Api, onOpen: (TitleCard) -> Unit, onBack: () -> Unit) {
    BackHandler(onBack = onBack)
    var query by remember { mutableStateOf("") }
    var submitted by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<List<TitleCard>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(query) {
        delay(350)
        submitted = query.trim()
    }
    LaunchedEffect(submitted) {
        if (submitted.isBlank()) {
            results = emptyList()
            loading = false
            error = null
            return@LaunchedEffect
        }
        loading = true
        error = null
        val found = withContext(Dispatchers.IO) { runCatching { api.search(submitted) } }
        loading = false
        found.onSuccess { results = it }.onFailure { error = it.message ?: "החיפוש נכשל." }
    }

    Column(Modifier.fillMaxSize().padding(top = 16.dp, start = PagePadding, end = PagePadding, bottom = 104.dp)) {
        BasicTextField(
            value = query,
            onValueChange = { query = it },
            singleLine = true,
            textStyle = TextStyle(color = Color.White, fontSize = 22.sp),
            cursorBrush = SolidColor(Color.White),
            decorationBox = { inner ->
                Box(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
                    if (query.isEmpty()) Text("סרטים, סדרות...", color = Color(0xFF666666), fontSize = 22.sp)
                    inner()
                    Box(Modifier.align(Alignment.BottomStart).fillMaxWidth().height(1.dp).background(Color.White.copy(alpha = 0.3f)))
                }
            },
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(16.dp))
        error?.let { Text(it, color = ErrorText) }
        if (loading) LoadingWheel(Modifier.padding(top = 8.dp))
        if (!loading && submitted.isNotBlank() && results.isEmpty() && error == null) {
            Text("לא נמצאו תוצאות.", color = Muted)
        }
        if (!loading && results.isNotEmpty()) {
            LazyVerticalGrid(
                columns = GridCells.Fixed(3),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
                contentPadding = PaddingValues(bottom = 24.dp),
            ) {
                items(results, key = { "${it.mediaType}-${it.tmdbId}" }) { item ->
                    PosterCard(item, onOpen = onOpen)
                }
            }
        }
    }
}

@Composable
fun TitleScreen(
    api: Api,
    mediaType: String,
    tmdbId: Int,
    onSeason: (Int) -> Unit,
    onPlay: (List<SourceHit>, Int, Int) -> Unit,
    onPerson: (Int) -> Unit,
    onBack: () -> Unit,
) {
    BackHandler(onBack = onBack)
    var title by remember { mutableStateOf<TitleDetails?>(null) }
    var sources by remember { mutableStateOf<List<SourceHit>>(emptyList()) }
    var playParts by remember { mutableStateOf<List<SourceHit>>(emptyList()) }
    var bound by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var sourcesLoading by remember { mutableStateOf(true) }
    var sourcesError by remember { mutableStateOf<String?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var nextSeason by remember { mutableStateOf(0) }
    var nextEpisode by remember { mutableStateOf(0) }
    var nextStarted by remember { mutableStateOf(false) }
    var reload by remember { mutableStateOf(0) }
    val heroHeight = (LocalConfiguration.current.screenHeightDp * 0.42f).dp

    LaunchedEffect(tmdbId, reload) {
        sourcesLoading = true
        sourcesError = null
        val detailsResult = withContext(Dispatchers.IO) { runCatching { api.title(mediaType, tmdbId) } }
        val details = detailsResult.getOrElse {
            error = it.message ?: "לא הצלחנו לטעון את הכותר."
            sourcesLoading = false
            return@LaunchedEffect
        }
        title = details
        val result = withContext(Dispatchers.IO) {
            runCatching {
                if (mediaType == "tv") {
                    val next = api.nextEpisode(tmdbId)
                    Triple(next.season, next.episode, next.started) to api.sources("tv", tmdbId, next.season, next.episode)
                } else {
                    Triple(0, 0, false) to api.sources("movie", tmdbId)
                }
            }
        }
        result.onSuccess { (next, payload) ->
            nextSeason = next.first
            nextEpisode = next.second
            nextStarted = next.third
            sources = payload.playable()
            playParts = payload.playParts()
            bound = payload.playback.bound && payload.playback.parts.isNotEmpty()
            status = when {
                mediaType == "tv" && next.third -> "עונה ${next.first} פרק ${next.second}"
                mediaType == "tv" -> "פרק 1"
                else -> "צפה"
            }
            sourcesLoading = false
        }.onFailure {
            sourcesError = it.message ?: "לא נמצא מקור כרגע."
            sourcesLoading = false
        }
    }
    if (error != null && title == null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text(error!!, color = ErrorText, modifier = Modifier.padding(24.dp)) }
        return
    }
    val details = title ?: run {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { LoadingWheel() }
        return
    }
    val qualities = bestPerQuality(sources)
    val playLabel = status.ifBlank { if (mediaType == "tv") "פרק 1" else "צפה" }

    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 104.dp)) {
        item {
            Box(Modifier.fillMaxWidth().height(heroHeight)) {
                AsyncImage(details.backdropUrl, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                HeroGradients()
                Column(Modifier.align(Alignment.BottomStart).fillMaxWidth().padding(PagePadding)) {
                    TouchSurface(onClick = onBack) {
                        Text("חזרה", color = Soft, modifier = Modifier.padding(bottom = 8.dp))
                    }
                    Text(details.title, color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.Black)
                    Text(
                        details.overview.orEmpty(),
                        color = Soft,
                        fontSize = 14.sp,
                        maxLines = 3,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(top = 8.dp),
                    )
                    Text(playLabel, color = Muted, fontSize = 14.sp, modifier = Modifier.padding(top = 12.dp))
                    when {
                        sourcesLoading -> LoadingPlayButton(Modifier.padding(top = 8.dp))
                        sourcesError != null && playParts.isEmpty() -> Text(sourcesError!!, color = ErrorText, fontSize = 14.sp, modifier = Modifier.padding(top = 8.dp))
                        bound -> Column(Modifier.padding(top = 8.dp)) {
                            PrimaryButton("נגן") {
                                onPlay(playParts, if (mediaType == "tv") nextSeason else 0, if (mediaType == "tv") nextEpisode else 0)
                            }
                        }
                        qualities.isEmpty() -> Text("אין מקור זמין כרגע.", color = Muted, fontSize = 14.sp, modifier = Modifier.padding(top = 8.dp))
                        else -> Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            qualities.forEachIndexed { index, source ->
                                val label = if (qualities.size == 1) "נגן" else qualityLabel(source.quality)
                                val play = {
                                    onPlay(
                                        listOf(source),
                                        if (mediaType == "tv") nextSeason else 0,
                                        if (mediaType == "tv") nextEpisode else 0,
                                    )
                                }
                                if (index == 0) PrimaryButton(label, onClick = play) else SecondaryButton(label, onClick = play)
                            }
                        }
                    }
                }
            }
        }
        if (mediaType == "tv" && details.seasons.isNotEmpty()) {
            item {
                LazyRow(
                    Modifier.padding(horizontal = PagePadding, vertical = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(details.seasons) { season ->
                        SecondaryButton("עונה ${season.seasonNumber}") { onSeason(season.seasonNumber) }
                    }
                }
            }
        }
        if (details.cast.isNotEmpty()) {
            item {
                Text("שחקנים", color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(horizontal = PagePadding, vertical = 10.dp))
                LazyRow(
                    contentPadding = PaddingValues(horizontal = PagePadding, vertical = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    items(details.cast) { person ->
                        TouchSurface(onClick = { person.id?.let(onPerson) }) {
                            Column(Modifier.width(88.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                                AsyncImage(
                                    person.profileUrl,
                                    person.name,
                                    Modifier.size(72.dp).clip(CircleShape).background(Color(0xFF222222)),
                                    contentScale = ContentScale.Crop,
                                )
                                Text(person.name, color = Color.White, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 8.dp))
                            }
                        }
                    }
                }
            }
        }
        item {
            TitleSettingsSection(
                api = api,
                mediaType = mediaType,
                tmdbId = tmdbId,
                season = if (mediaType == "tv") nextSeason else null,
                episode = if (mediaType == "tv") nextEpisode else null,
                onSourcesChanged = { reload += 1 },
            )
        }
    }
}

@Composable
fun SeasonScreen(
    api: Api,
    tmdbId: Int,
    season: Int,
    onPlay: (List<SourceHit>, Int) -> Unit,
    onSeason: (Int) -> Unit,
    onBack: () -> Unit,
) {
    BackHandler(onBack = onBack)
    var data by remember { mutableStateOf<SeasonDetails?>(null) }
    var groups by remember { mutableStateOf(emptyMap<Int, List<SourceHit>>()) }
    var episodePlayback by remember { mutableStateOf(emptyMap<Int, List<SourceHit>>()) }
    var sourcesLoading by remember { mutableStateOf(true) }
    var sourcesError by remember { mutableStateOf<String?>(null) }
    var openEpisode by remember { mutableStateOf<Int?>(null) }
    var reload by remember { mutableStateOf(0) }
    LaunchedEffect(season, reload) {
        sourcesLoading = true
        sourcesError = null
        val seasonResult = withContext(Dispatchers.IO) { runCatching { api.season(tmdbId, season) } }
        val seasonData = seasonResult.getOrElse {
            sourcesError = it.message ?: "לא הצלחנו לטעון את העונה."
            sourcesLoading = false
            return@LaunchedEffect
        }
        data = seasonData
        val sourcesResult = withContext(Dispatchers.IO) {
            runCatching {
                val payload = api.sources("tv", tmdbId, season)
                val bindings = api.seasonBindings(tmdbId, season)
                payload to bindings
            }
        }
        sourcesResult.onSuccess { (payload, bindings) ->
            groups = payload.groups.associate { (it.episode ?: 0) to it.qualities.flatMap { quality -> quality.sources } }
            episodePlayback = bindings
            sourcesLoading = false
        }.onFailure {
            sourcesError = it.message ?: "לא נמצאו מקורות."
            sourcesLoading = false
        }
    }
    val seasonData = data ?: run {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            if (sourcesError != null) {
                Text(sourcesError ?: "", color = ErrorText, modifier = Modifier.padding(24.dp))
            } else {
                LoadingWheel()
            }
        }
        return
    }
    val heroImage = seasonData.posterUrl ?: seasonData.show.backdropUrl
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 104.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item {
            Box(Modifier.fillMaxWidth().height(180.dp)) {
                AsyncImage(heroImage, null, Modifier.fillMaxSize().alpha(0.45f), contentScale = ContentScale.Crop)
                Column(Modifier.align(Alignment.BottomStart).padding(PagePadding)) {
                    TouchSurface(onClick = onBack) { Text(seasonData.show.title, color = Soft, fontSize = 14.sp) }
                    Text("עונה $season", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.Black, modifier = Modifier.padding(top = 6.dp))
                    LazyRow(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(seasonData.show.seasons) { item ->
                            SecondaryButton("${item.seasonNumber}", selected = item.seasonNumber == season) { onSeason(item.seasonNumber) }
                        }
                    }
                }
            }
        }
        sourcesError?.let { message ->
            item { Text(message, color = ErrorText, fontSize = 14.sp, modifier = Modifier.padding(horizontal = PagePadding)) }
        }
        items(seasonData.episodes, key = { it.episodeNumber }) { episode ->
            val sources = groups[episode.episodeNumber].orEmpty()
            val qualities = bestPerQuality(sources)
            val boundParts = episodePlayback[episode.episodeNumber].orEmpty()
            Column(
                Modifier
                    .fillMaxWidth()
                    .padding(horizontal = PagePadding)
                    .clip(RoundedCornerShape(6.dp))
                    .background(Elevated)
                    .padding(12.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("${episode.episodeNumber}", color = Muted, fontSize = 20.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.width(32.dp))
                    if (episode.stillUrl != null) {
                        AsyncImage(
                            episode.stillUrl,
                            episode.name,
                            Modifier
                                .width(112.dp)
                                .height(63.dp)
                                .clip(RoundedCornerShape(4.dp))
                                .background(Color(0xFF222222)),
                            contentScale = ContentScale.Crop,
                        )
                    }
                    Column(Modifier.weight(1f).padding(horizontal = 8.dp)) {
                        Text(episode.name, color = Color.White, fontWeight = FontWeight.SemiBold)
                        episode.overview?.let {
                            Text(it, color = Muted, fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 4.dp))
                        }
                    }
                }
                Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    when {
                        sourcesLoading -> LoadingPlayButton()
                        boundParts.isNotEmpty() -> PrimaryButton("נגן") { onPlay(boundParts, episode.episodeNumber) }
                        qualities.isNotEmpty() -> qualities.forEachIndexed { index, source ->
                            val label = if (qualities.size == 1) "נגן" else qualityLabel(source.quality)
                            val click = { onPlay(listOf(source), episode.episodeNumber) }
                            if (index == 0) PrimaryButton(label, onClick = click) else SecondaryButton(label, onClick = click)
                        }
                        else -> Text("אין מקור", color = Muted, fontSize = 14.sp)
                    }
                    SecondaryButton("מקור") { openEpisode = if (openEpisode == episode.episodeNumber) null else episode.episodeNumber }
                }
                if (openEpisode == episode.episodeNumber) {
                    Column(Modifier.padding(top = 14.dp), verticalArrangement = Arrangement.spacedBy(18.dp)) {
                        SourceSettings(api, "tv", tmdbId, season, episode.episodeNumber, onSaved = { reload += 1 })
                        SubtitleSettings(api, "tv", tmdbId, season, episode.episodeNumber)
                    }
                }
            }
        }
    }
}

@Composable
fun PersonScreen(
    api: Api,
    personId: Int,
    onOpen: (TitleCard) -> Unit,
    onBack: () -> Unit,
) {
    BackHandler(onBack = onBack)
    var person by remember { mutableStateOf<PersonDetails?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(personId) {
        person = null
        error = null
        val result = withContext(Dispatchers.IO) { runCatching { api.person(personId) } }
        result.onSuccess { person = it }.onFailure { error = it.message ?: "לא הצלחנו לטעון את השחקן." }
    }
    if (error != null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text(error!!, color = ErrorText) }
        return
    }
    val details = person ?: run {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { LoadingWheel() }
        return
    }
    LazyColumn(Modifier.fillMaxSize().padding(top = 16.dp), contentPadding = PaddingValues(bottom = 104.dp)) {
        item {
            TouchSurface(onClick = onBack, modifier = Modifier.padding(horizontal = PagePadding)) {
                Text("חזרה", color = Muted, modifier = Modifier.padding(6.dp))
            }
            Row(Modifier.padding(horizontal = PagePadding, vertical = 16.dp), verticalAlignment = Alignment.Top) {
                AsyncImage(
                    details.profileUrl,
                    details.name,
                    Modifier.size(96.dp).clip(CircleShape).background(Color(0xFF222222)),
                    contentScale = ContentScale.Crop,
                )
                Column(Modifier.padding(start = 16.dp).weight(1f)) {
                    Text(details.name, color = Color.White, fontSize = 24.sp, fontWeight = FontWeight.Black)
                    details.biography?.let {
                        Text(it, color = Color(0xFFD0D0D0), fontSize = 13.sp, maxLines = 8, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 8.dp))
                    }
                }
            }
            Text("שיחק/ה גם ב", color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(horizontal = PagePadding, vertical = 12.dp))
        }
        item {
            LazyRow(
                contentPadding = PaddingValues(horizontal = PagePadding, vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                items(details.credits, key = { "${it.mediaType}-${it.tmdbId}" }) { item ->
                    PosterCard(item, Modifier.width(118.dp), onOpen = onOpen)
                }
            }
        }
    }
}
