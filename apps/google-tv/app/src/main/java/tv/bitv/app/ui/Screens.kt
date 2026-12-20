package tv.bitv.app.ui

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
import androidx.compose.foundation.lazy.rememberLazyListState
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
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tv.bitv.app.AppUpdater
import tv.bitv.app.BuildConfig
import tv.bitv.app.data.Api
import tv.bitv.app.data.HomeData
import tv.bitv.app.data.PersonDetails
import tv.bitv.app.data.SeasonDetails
import tv.bitv.app.data.SourceHit
import tv.bitv.app.data.TitleCard
import tv.bitv.app.data.TitleDetails
import tv.bitv.app.data.TvUpdate
import java.io.File

@Composable
fun AppTopBar(
    current: String,
    onHome: () -> Unit,
    onSearch: () -> Unit,
    onSetup: () -> Unit,
    modifier: Modifier = Modifier,
    contentFocus: FocusRequester? = null,
) {
    val focusManager = LocalFocusManager.current
    Row(
        modifier
            .fillMaxWidth()
            .background(Brush.verticalGradient(listOf(Bg.copy(alpha = 0.96f), Bg.copy(alpha = 0.72f), Color.Transparent)))
            .padding(horizontal = PagePadding, vertical = 16.dp)
            .onPreviewKeyEvent { event ->
                if (event.type != KeyEventType.KeyDown || event.key != Key.DirectionDown) return@onPreviewKeyEvent false
                val restored = contentFocus != null && runCatching { contentFocus.requestFocus() }.isSuccess
                restored || focusManager.moveFocus(FocusDirection.Down)
            },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        BrandWordmark(height = 34.dp, modifier = Modifier.padding(horizontal = 4.dp, vertical = 2.dp))
        Spacer(Modifier.width(20.dp))
        NavLink("בית", selected = current == "home", onClick = onHome)
        Spacer(Modifier.width(10.dp))
        NavLink("חיפוש", selected = current == "search", onClick = onSearch)
        Spacer(Modifier.weight(1f))
        NavLink("שרת", selected = false, onClick = onSetup)
    }
}

@Composable
private fun NavLink(label: String, selected: Boolean, onClick: () -> Unit) {
    FocusSurface(onClick = onClick) { focused ->
        Text(
            label,
            color = if (selected || focused) Color.White else Color(0xFFE5E5E5),
            fontSize = 15.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
        )
    }
}

@Composable
fun SetupScreen(initialUrl: String, onConnected: (String) -> Unit) {
    var url by remember { mutableStateOf(initialUrl) }
    var error by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier.fillMaxSize().padding(64.dp),
        verticalArrangement = Arrangement.Center,
    ) {
        BrandWordmark(height = 56.dp)
        Spacer(Modifier.height(12.dp))
        Text("האפליקציה מתחברת לשרת שבמחשב.", color = Color.White, fontSize = 20.sp)
        Spacer(Modifier.height(24.dp))
        BasicTextField(
            value = url,
            onValueChange = { url = it },
            singleLine = true,
            textStyle = TextStyle(color = Color.White, fontSize = 20.sp, fontFamily = Ploni, textDirection = androidx.compose.ui.text.style.TextDirection.Ltr),
            cursorBrush = SolidColor(Color.White),
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(4.dp))
                .background(Elevated)
                .padding(16.dp),
        )
        Spacer(Modifier.height(16.dp))
        PrimaryButton(if (loading) "מתחבר..." else "התחבר", enabled = !loading) {
            loading = true
            error = null
        }
        error?.let { Text(it, color = ErrorText, modifier = Modifier.padding(top = 16.dp)) }
    }

    LaunchedEffect(loading) {
        if (!loading) return@LaunchedEffect
        val clean = url.trim().trimEnd('/')
        val ok = withContext(Dispatchers.IO) {
            runCatching { Api(clean).health() }.getOrDefault(false)
        }
        loading = false
        if (ok) onConnected(clean) else error = "לא הצלחתי להתחבר לשרת."
    }
}

@Composable
fun HomeScreen(
    api: Api,
    onOpen: (TitleCard) -> Unit,
    onContinue: (TitleCard) -> Unit,
    onSearch: () -> Unit,
    onSetup: () -> Unit,
    onHome: () -> Unit = {},
) {
    var data by remember { mutableStateOf<HomeData?>(null) }
    var continueItems by remember { mutableStateOf<List<TitleCard>>(emptyList()) }
    var update by remember { mutableStateOf<TvUpdate?>(null) }
    var updateStatus by remember { mutableStateOf<String?>(null) }
    var updating by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val heroHeight = (LocalConfiguration.current.screenHeightDp * 0.72f).dp
    val watchFocus = remember { FocusRequester() }
    val homeListState = rememberLazyListState()
    LaunchedEffect(api) {
        withContext(Dispatchers.IO) {
            data = runCatching { api.home() }.getOrElse { error = "לא הצלחנו לטעון את דף הבית."; null }
            continueItems = runCatching { api.continueWatching() }.getOrDefault(emptyList())
            update = runCatching { api.tvUpdate() }.getOrNull()
        }
    }
    if (error != null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text(error!!, color = ErrorText) }
        return
    }
    val home = data ?: run {
        Box(Modifier.fillMaxSize()) {
            HomeSkeleton()
            AppTopBar(current = "home", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = watchFocus, modifier = Modifier.align(Alignment.TopCenter))
        }
        return
    }
    LaunchedEffect(home.hero) {
        if (home.hero != null) runCatching { watchFocus.requestFocus() }
    }

    PivotScrolling(0.28f) {
        Box(Modifier.fillMaxSize()) {
            LazyColumn(Modifier.fillMaxSize(), state = homeListState, contentPadding = PaddingValues(bottom = 48.dp)) {
                val hero = home.hero
                if (hero != null) {
                    item {
                        Box(Modifier.fillMaxWidth().height(heroHeight)) {
                            AsyncImage(hero.backdropUrl, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                            HeroGradients()
                            Column(
                                Modifier.align(Alignment.BottomStart).fillMaxWidth().padding(start = PagePadding, end = PagePadding, bottom = 96.dp),
                                horizontalAlignment = Alignment.Start,
                            ) {
                                Text(hero.title, color = Color.White, fontSize = 40.sp, fontWeight = FontWeight.Black, fontFamily = Almoni, textAlign = TextAlign.Right, modifier = Modifier.fillMaxWidth(0.62f))
                                Text(
                                    hero.overview.orEmpty(),
                                    color = Soft,
                                    fontSize = 16.sp,
                                    lineHeight = 24.sp,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis,
                                    textAlign = TextAlign.Right,
                                    modifier = Modifier.padding(top = 12.dp).fillMaxWidth(0.52f),
                                )
                                PrimaryButton(
                                    "צפה",
                                    modifier = Modifier.padding(top = 20.dp).onFocusChanged { focus ->
                                        if (focus.isFocused) scope.launch { homeListState.scrollToItem(0) }
                                    },
                                    focusRequester = watchFocus,
                                ) { onOpen(hero) }
                            }
                        }
                    }
                } else {
                    item { Spacer(Modifier.height(88.dp)) }
                }
                val pendingUpdate = update
                if (pendingUpdate != null && pendingUpdate.available && pendingUpdate.versionCode > BuildConfig.VERSION_CODE) {
                    item {
                        Row(
                            Modifier.fillMaxWidth().padding(horizontal = PagePadding, vertical = 8.dp),
                            horizontalArrangement = Arrangement.spacedBy(16.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                updateStatus ?: "יש עדכון לאפליקציה: גרסה ${pendingUpdate.versionName}",
                                color = Color.White,
                                fontSize = 16.sp,
                            )
                            PrimaryButton(if (updating) "מעדכן..." else "עדכן") {
                                if (updating) return@PrimaryButton
                                if (!AppUpdater.canInstall(context)) {
                                    updateStatus = "צריך לאשר התקנת עדכונים עבור BiTV, ואז ללחוץ שוב על עדכן."
                                    AppUpdater.openInstallPermission(context)
                                    return@PrimaryButton
                                }
                                updating = true
                                updateStatus = "מוריד עדכון..."
                                scope.launch {
                                    val result = withContext(Dispatchers.IO) {
                                        runCatching {
                                            val apk = File(context.cacheDir, "updates/bitv.apk")
                                            AppUpdater.download(api.absoluteUrl(pendingUpdate.apkPath), apk) { percent ->
                                                android.os.Handler(android.os.Looper.getMainLooper()).post {
                                                    updateStatus = "מוריד עדכון... $percent%"
                                                }
                                            }
                                            apk
                                        }
                                    }
                                    updating = false
                                    result.onSuccess { apk ->
                                        updateStatus = "פותח התקנה..."
                                        runCatching { AppUpdater.install(context, apk) }
                                            .onFailure { updateStatus = "לא הצלחנו לפתוח את מסך ההתקנה." }
                                    }.onFailure {
                                        updateStatus = "הורדת העדכון נכשלה."
                                    }
                                }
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
            AppTopBar(current = "home", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = watchFocus, modifier = Modifier.align(Alignment.TopCenter))
        }
    }
}

@Composable
fun SearchScreen(api: Api, onOpen: (TitleCard) -> Unit, onBack: () -> Unit, onHome: () -> Unit, onSetup: () -> Unit) {
    BackHandler(onBack = onBack)
    var query by remember { mutableStateOf("") }
    var submitted by remember { mutableStateOf("") }
    var results by remember { mutableStateOf<List<TitleCard>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val fieldFocus = remember { FocusRequester() }
    val focusManager = LocalFocusManager.current

    LaunchedEffect(Unit) { runCatching { fieldFocus.requestFocus() } }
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
        found.onSuccess { results = it }.onFailure { error = "החיפוש נכשל." }
    }

    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize().padding(top = 88.dp, start = PagePadding, end = PagePadding)) {
            BasicTextField(
                value = query,
                onValueChange = { query = it },
                singleLine = true,
                textStyle = TextStyle(color = Color.White, fontSize = 26.sp, fontFamily = Ploni),
                cursorBrush = SolidColor(Color.White),
                decorationBox = { inner ->
                    Box(Modifier.fillMaxWidth().padding(vertical = 12.dp)) {
                        if (query.isEmpty()) Text("סרטים, סדרות...", color = Color(0xFF666666), fontSize = 26.sp)
                        inner()
                        Box(Modifier.align(Alignment.BottomStart).fillMaxWidth().height(1.dp).background(Color.White.copy(alpha = 0.3f)))
                    }
                },
                modifier = Modifier.width(520.dp).focusRequester(fieldFocus).onPreviewKeyEvent { event ->
                    if (event.type != KeyEventType.KeyDown || event.key != Key.DirectionUp) return@onPreviewKeyEvent false
                    focusManager.moveFocus(FocusDirection.Up)
                },
            )
            Spacer(Modifier.height(24.dp))
            error?.let { Text(it, color = ErrorText) }
            if (loading) GridSkeleton()
            if (!loading && submitted.isNotBlank() && results.isEmpty() && error == null) {
                Text("לא נמצאו תוצאות.", color = Muted)
            }
            if (!loading && results.isNotEmpty()) {
                LazyVerticalGrid(
                    columns = GridCells.Fixed(6),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                    contentPadding = PaddingValues(bottom = 40.dp),
                ) {
                    items(results, key = { "${it.mediaType}-${it.tmdbId}" }) { item ->
                        PosterCard(item, onOpen = onOpen)
                    }
                }
            }
        }
        AppTopBar(current = "search", onHome = onHome, onSearch = {}, onSetup = onSetup, contentFocus = fieldFocus, modifier = Modifier.align(Alignment.TopCenter))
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
    onHome: () -> Unit,
    onSearch: () -> Unit,
    onSetup: () -> Unit,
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
    val playFocus = remember { FocusRequester() }
    val heroHeight = (LocalConfiguration.current.screenHeightDp * 0.72f).dp

    LaunchedEffect(tmdbId, reload) {
        sourcesLoading = true
        sourcesError = null
        val result = withContext(Dispatchers.IO) {
            runCatching {
                val details = api.title(mediaType, tmdbId)
                title = details
                if (mediaType == "tv") {
                    val next = api.nextEpisode(tmdbId)
                    nextSeason = next.season
                    nextEpisode = next.episode
                    nextStarted = next.started
                    api.sources("tv", tmdbId, next.season, next.episode)
                } else {
                    api.sources("movie", tmdbId)
                }
            }
        }
        result.onSuccess { payload ->
            sources = payload.playable()
            playParts = payload.playParts()
            bound = payload.playback.bound && payload.playback.parts.isNotEmpty()
            status = when {
                mediaType == "tv" && nextStarted -> "עונה $nextSeason פרק $nextEpisode"
                mediaType == "tv" -> "פרק 1"
                else -> "צפה"
            }
            sourcesLoading = false
        }.onFailure {
            if (title == null) error = "לא הצלחנו לטעון את הכותר."
            sourcesError = "לא נמצא מקור כרגע."
            sourcesLoading = false
        }
    }
    LaunchedEffect(playParts, sources, sourcesLoading, title) {
        if (!sourcesLoading && title != null) runCatching { playFocus.requestFocus() }
    }
    if (error != null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text(error!!, color = ErrorText) }
        return
    }
    val details = title ?: run {
        Box(Modifier.fillMaxSize()) {
            TitleSkeleton()
            AppTopBar(current = "", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = playFocus, modifier = Modifier.align(Alignment.TopCenter))
        }
        return
    }
    val qualities = bestPerQuality(sources)
    val playLabel = status.ifBlank { if (mediaType == "tv") "פרק 1" else "צפה" }
    val playReady = !sourcesLoading && (bound || qualities.isNotEmpty())
    val focusSeasons = !playReady && mediaType == "tv" && details.seasons.isNotEmpty()
    val focusCast = !playReady && !focusSeasons && details.cast.isNotEmpty()

    PivotScrolling(0.35f) {
        Box(Modifier.fillMaxSize()) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 40.dp)) {
                item {
                    Box(Modifier.fillMaxWidth().height(heroHeight)) {
                        AsyncImage(details.backdropUrl, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                        HeroGradients()
                        Column(
                            Modifier.align(Alignment.BottomStart).fillMaxWidth().padding(start = PagePadding, end = PagePadding, bottom = 56.dp),
                            horizontalAlignment = Alignment.Start,
                        ) {
                            Text(details.title, color = Color.White, fontSize = 42.sp, fontWeight = FontWeight.Black, fontFamily = Almoni, textAlign = TextAlign.Right, modifier = Modifier.fillMaxWidth(0.62f))
                            Text(
                                details.overview.orEmpty(),
                                color = Soft,
                                fontSize = 16.sp,
                                lineHeight = 24.sp,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                                textAlign = TextAlign.Right,
                                modifier = Modifier.padding(top = 12.dp).fillMaxWidth(0.52f),
                            )
                            Text(playLabel, color = Muted, fontSize = 14.sp, modifier = Modifier.padding(top = 18.dp))
                            when {
                                sourcesLoading -> Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    SkeletonBox(Modifier.width(88.dp).height(42.dp))
                                    SkeletonBox(Modifier.width(88.dp).height(42.dp))
                                }
                                sourcesError != null && playParts.isEmpty() -> Text(sourcesError!!, color = ErrorText, fontSize = 14.sp, modifier = Modifier.padding(top = 10.dp))
                                bound -> Column(Modifier.padding(top = 10.dp)) {
                                    PrimaryButton("נגן", focusRequester = playFocus) {
                                        onPlay(playParts, if (mediaType == "tv") nextSeason else 0, if (mediaType == "tv") nextEpisode else 0)
                                    }
                                    Text(
                                        if (playParts.size > 1) "${playParts.size} חלקים ינוגנו כסרט אחד." else "מנגן את המקור שנבחר בהגדרות.",
                                        color = Muted,
                                        fontSize = 14.sp,
                                        modifier = Modifier.padding(top = 8.dp),
                                    )
                                }
                                qualities.isEmpty() -> Text("אין מקור זמין כרגע.", color = Muted, fontSize = 14.sp, modifier = Modifier.padding(top = 10.dp))
                                else -> Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                    qualities.forEachIndexed { index, source ->
                                        val label = if (qualities.size == 1) "נגן" else qualityLabel(source.quality)
                                        val play = {
                                            onPlay(
                                                listOf(source),
                                                if (mediaType == "tv") nextSeason else 0,
                                                if (mediaType == "tv") nextEpisode else 0,
                                            )
                                        }
                                        if (index == 0) PrimaryButton(label, focusRequester = playFocus, onClick = play)
                                        else SecondaryButton(label, onClick = play)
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
                                SecondaryButton(
                                    "עונה ${season.seasonNumber}",
                                    focusRequester = if (focusSeasons && season.seasonNumber == details.seasons.first().seasonNumber) playFocus else null,
                                ) { onSeason(season.seasonNumber) }
                            }
                        }
                    }
                }
                if (details.cast.isNotEmpty()) {
                    item {
                        Text("שחקנים", color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, fontFamily = Almoni, modifier = Modifier.padding(horizontal = PagePadding, vertical = 10.dp))
                        LazyRow(
                            contentPadding = PaddingValues(horizontal = PagePadding, vertical = 8.dp),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            items(details.cast) { person ->
                                FocusSurface(
                                    onClick = { person.id?.let(onPerson) },
                                    focusRequester = if (focusCast && person == details.cast.first()) playFocus else null,
                                ) {
                                    Column(Modifier.width(96.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                                        AsyncImage(
                                            person.profileUrl,
                                            person.name,
                                            Modifier.size(88.dp).clip(CircleShape).background(Color(0xFF222222)),
                                            contentScale = ContentScale.Crop,
                                        )
                                        Text(person.name, color = Color.White, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 8.dp))
                                        person.character?.let { Text(it, color = Muted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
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
                        focusRequester = if (!playReady && !focusSeasons && !focusCast) playFocus else null,
                    )
                }
            }
            AppTopBar(current = "", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = playFocus, modifier = Modifier.align(Alignment.TopCenter))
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
    onHome: () -> Unit,
    onSearch: () -> Unit,
    onSetup: () -> Unit,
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
        val result = withContext(Dispatchers.IO) {
            runCatching {
                val seasonData = api.season(tmdbId, season)
                val payload = api.sources("tv", tmdbId, season)
                val bindings = api.seasonBindings(tmdbId, season)
                Triple(seasonData, payload, bindings)
            }
        }
        result.onSuccess { (seasonData, payload, bindings) ->
            data = seasonData
            groups = payload.groups.associate { (it.episode ?: 0) to it.qualities.flatMap { quality -> quality.sources } }
            episodePlayback = bindings
            sourcesLoading = false
        }.onFailure {
            sourcesError = "לא נמצאו מקורות."
            sourcesLoading = false
        }
    }
    val playFocus = remember { FocusRequester() }
    val seasonData = data ?: run {
        Box(Modifier.fillMaxSize()) {
            TitleSkeleton()
            AppTopBar(current = "", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = playFocus, modifier = Modifier.align(Alignment.TopCenter))
        }
        return
    }
    LaunchedEffect(groups, episodePlayback, sourcesLoading) {
        if (!sourcesLoading) runCatching { playFocus.requestFocus() }
    }
    val firstPlayable = seasonData.episodes.firstOrNull {
        episodePlayback[it.episodeNumber].orEmpty().isNotEmpty() || groups[it.episodeNumber].orEmpty().isNotEmpty()
    }?.episodeNumber
    val heroImage = seasonData.posterUrl ?: seasonData.show.backdropUrl
    val heroHeight = (LocalConfiguration.current.screenHeightDp * 0.42f).dp

    PivotScrolling(0.4f) {
        Box(Modifier.fillMaxSize()) {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = 40.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                item {
                    Box(Modifier.fillMaxWidth().height(heroHeight)) {
                        AsyncImage(heroImage, null, Modifier.fillMaxSize().alpha(0.45f), contentScale = ContentScale.Crop)
                        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.2f), Bg.copy(alpha = 0.55f), Bg))))
                        Column(Modifier.align(Alignment.BottomStart).padding(horizontal = PagePadding, vertical = 24.dp)) {
                            FocusSurface(onClick = onBack, focusRequester = if (firstPlayable == null) playFocus else null) {
                                Text(seasonData.show.title, color = Color(0xFFD0D0D0), fontSize = 14.sp, modifier = Modifier.padding(4.dp))
                            }
                            Text("עונה $season", color = Color.White, fontSize = 36.sp, fontWeight = FontWeight.Black, fontFamily = Almoni, modifier = Modifier.padding(top = 6.dp))
                            LazyRow(Modifier.padding(top = 14.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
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
                            .clip(RoundedCornerShape(4.dp))
                            .background(Elevated)
                            .padding(12.dp),
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("${episode.episodeNumber}", color = Muted, fontSize = 24.sp, fontWeight = FontWeight.SemiBold, modifier = Modifier.width(44.dp))
                            Box(Modifier.width(150.dp).height(84.dp).clip(RoundedCornerShape(3.dp)).background(Color(0xFF222222)), contentAlignment = Alignment.Center) {
                                if (episode.stillUrl != null) {
                                    AsyncImage(episode.stillUrl, null, Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
                                } else {
                                    Text("${episode.episodeNumber}", color = Color(0xFF808080))
                                }
                            }
                            Column(Modifier.weight(1f).padding(horizontal = 14.dp)) {
                                Text(episode.name, color = Color.White, fontWeight = FontWeight.SemiBold, fontFamily = Almoni)
                                episode.overview?.let {
                                    Text(it, color = Muted, fontSize = 14.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 4.dp))
                                }
                            }
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                                when {
                                    sourcesLoading -> SkeletonBox(Modifier.width(64.dp).height(36.dp))
                                    boundParts.isNotEmpty() -> PrimaryButton("נגן", focusRequester = if (episode.episodeNumber == firstPlayable) playFocus else null) {
                                        onPlay(boundParts, episode.episodeNumber)
                                    }
                                    qualities.isNotEmpty() -> qualities.forEachIndexed { index, source ->
                                        val label = if (qualities.size == 1) "נגן" else qualityLabel(source.quality)
                                        val click = { onPlay(listOf(source), episode.episodeNumber) }
                                        val requester = if (episode.episodeNumber == firstPlayable && index == 0) playFocus else null
                                        if (index == 0) PrimaryButton(label, focusRequester = requester, onClick = click)
                                        else SecondaryButton(label, onClick = click)
                                    }
                                    else -> Text("אין מקור", color = Muted, fontSize = 14.sp)
                                }
                                FocusSurface(onClick = { openEpisode = if (openEpisode == episode.episodeNumber) null else episode.episodeNumber }) {
                                    Text("מקור", color = Muted, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp))
                                }
                            }
                        }
                        if (openEpisode == episode.episodeNumber) {
                            Column(Modifier.padding(top = 14.dp), verticalArrangement = Arrangement.spacedBy(24.dp)) {
                                Box(Modifier.fillMaxWidth().height(1.dp).background(Color.White.copy(alpha = 0.1f)))
                                SourceSettings(api, "tv", tmdbId, season, episode.episodeNumber, onSaved = { reload += 1 })
                                SubtitleSettings(api, "tv", tmdbId, season, episode.episodeNumber)
                            }
                        }
                    }
                }
                item {
                    TitleSettingsSection(api, "tv", tmdbId, season = season, episode = null)
                }
            }
            AppTopBar(current = "", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = playFocus, modifier = Modifier.align(Alignment.TopCenter))
        }
    }
}

@Composable
fun PersonScreen(
    api: Api,
    personId: Int,
    onOpen: (TitleCard) -> Unit,
    onBack: () -> Unit,
    onHome: () -> Unit,
    onSearch: () -> Unit,
    onSetup: () -> Unit,
) {
    BackHandler(onBack = onBack)
    var person by remember { mutableStateOf<PersonDetails?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    val backFocus = remember { FocusRequester() }
    LaunchedEffect(personId) {
        person = null
        error = null
        val result = withContext(Dispatchers.IO) { runCatching { api.person(personId) } }
        result.onSuccess { person = it }.onFailure { error = "לא הצלחנו לטעון את השחקן." }
    }
    if (error != null) {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text(error!!, color = ErrorText) }
        return
    }
    val details = person ?: run {
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { Text("טוען...", color = Muted) }
        return
    }
    Box(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize().padding(top = 88.dp), contentPadding = PaddingValues(bottom = 40.dp)) {
            item {
                FocusSurface(onClick = onBack, focusRequester = backFocus, modifier = Modifier.padding(horizontal = PagePadding)) {
                    Text("חזרה", color = Muted, fontSize = 14.sp, modifier = Modifier.padding(6.dp))
                }
                Row(Modifier.padding(horizontal = PagePadding, vertical = 16.dp), verticalAlignment = Alignment.Top) {
                    AsyncImage(
                        details.profileUrl,
                        details.name,
                        Modifier.size(150.dp).clip(CircleShape).background(Color(0xFF222222)),
                        contentScale = ContentScale.Crop,
                    )
                    Column(Modifier.padding(start = 24.dp).weight(1f)) {
                        Text(details.name, color = Color.White, fontSize = 34.sp, fontWeight = FontWeight.Black, fontFamily = Almoni)
                        details.biography?.let {
                            Text(it, color = Color(0xFFD0D0D0), fontSize = 14.sp, lineHeight = 24.sp, modifier = Modifier.padding(top = 12.dp))
                        }
                    }
                }
                Text("שיחק/ה גם ב", color = Color.White, fontSize = 18.sp, fontWeight = FontWeight.SemiBold, fontFamily = Almoni, modifier = Modifier.padding(horizontal = PagePadding, vertical = 12.dp))
            }
            item {
                LazyRow(
                    contentPadding = PaddingValues(horizontal = PagePadding, vertical = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    items(details.credits, key = { "${it.mediaType}-${it.tmdbId}" }) { item ->
                        PosterCard(item, Modifier.width(132.dp), onOpen = onOpen)
                    }
                }
            }
        }
        AppTopBar(current = "", onHome = onHome, onSearch = onSearch, onSetup = onSetup, contentFocus = backFocus, modifier = Modifier.align(Alignment.TopCenter))
    }
}
