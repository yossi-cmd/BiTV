package tv.bitv.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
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
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tv.bitv.app.data.Api
import tv.bitv.app.data.Prefs
import tv.bitv.app.data.SourceHit
import tv.bitv.app.data.SubtitleCatalog
import tv.bitv.app.data.SubtitleOption

@Composable
fun TitleSettingsSection(
    api: Api,
    mediaType: String,
    tmdbId: Int,
    season: Int? = null,
    episode: Int? = null,
    onSourcesChanged: () -> Unit = {},
    focusRequester: FocusRequester? = null,
) {
    var open by remember { mutableStateOf(false) }
    val canBindSource = mediaType == "movie" || (season != null && season > 0 && episode != null && episode > 0)
    Column(Modifier.fillMaxWidth().padding(horizontal = PagePadding, vertical = 24.dp)) {
        FocusSurface(onClick = { open = !open }, focusRequester = focusRequester) {
            Text(
                if (open) "סגור הגדרות" else "הגדרות",
                color = Muted,
                fontSize = 15.sp,
                modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp),
            )
        }
        if (open) {
            Column(
                Modifier
                    .padding(top = 16.dp)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(4.dp))
                    .background(Elevated)
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(28.dp),
            ) {
                if (canBindSource) {
                    SourceSettings(
                        api = api,
                        mediaType = mediaType,
                        tmdbId = tmdbId,
                        season = season ?: 0,
                        episode = episode ?: 0,
                        onSaved = onSourcesChanged,
                    )
                }
                SubtitleSettings(
                    api = api,
                    mediaType = mediaType,
                    tmdbId = tmdbId,
                    season = season ?: 0,
                    episode = episode ?: 0,
                )
            }
        }
    }
}

@Composable
fun SourceSettings(
    api: Api,
    mediaType: String,
    tmdbId: Int,
    season: Int,
    episode: Int,
    onSaved: () -> Unit = {},
) {
    var options by remember { mutableStateOf<List<SourceHit>>(emptyList()) }
    var parts by remember { mutableStateOf<List<SourceHit>>(emptyList()) }
    var bound by remember { mutableStateOf(false) }
    var query by remember { mutableStateOf("") }
    var loading by remember { mutableStateOf(true) }
    var saving by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    fun same(a: SourceHit, b: SourceHit) = a.sourceKey == b.sourceKey && a.messageId == b.messageId

    suspend fun load(search: String?) {
        loading = true
        error = null
        val payload = withContext(Dispatchers.IO) {
            runCatching {
                api.sourceOptions(
                    mediaType,
                    tmdbId,
                    if (mediaType == "tv") season else null,
                    if (mediaType == "tv") episode else null,
                    search,
                )
            }.getOrNull()
        }
        loading = false
        if (payload == null) {
            error = "לא הצלחנו לטעון את רשימת המקורות."
            return
        }
        options = payload.options
        parts = payload.bindingParts
        bound = payload.bindingParts.isNotEmpty()
    }

    LaunchedEffect(mediaType, tmdbId, season, episode) { load(null) }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text("מקור מדויק", color = Color.White, fontWeight = FontWeight.SemiBold, fontFamily = Almoni, fontSize = 17.sp)
        Text(
            "אפשר לבחור קובץ מסוים, או לחבר כמה חלקים לפי הסדר. בניגון זה יופיע כסרט אחד ארוך.",
            color = Muted,
            fontSize = 14.sp,
        )
        if (parts.isNotEmpty()) {
            Text(if (bound) "המקור השמור" else "החלקים שנבחרו", color = Muted, fontSize = 14.sp)
            parts.forEachIndexed { index, part ->
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(4.dp)).background(Color.Black.copy(alpha = 0.3f)).padding(10.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text("${index + 1}", color = Muted, modifier = Modifier.width(22.dp))
                    Column(Modifier.weight(1f)) {
                        Text(part.label(), color = Color.White, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(
                            "${part.sourceTitle.orEmpty()} · ${qualityLabel(part.quality)} · ${formatBytes(part.sizeBytes)}",
                            color = Color(0xFF8C8C8C),
                            fontSize = 12.sp,
                        )
                    }
                    SecondaryButton("למעלה", onClick = {
                        if (index > 0) {
                            parts = parts.toMutableList().also { it[index] = it[index - 1]; it[index - 1] = part }
                            status = null
                        }
                    })
                    SecondaryButton("למטה", onClick = {
                        if (index < parts.lastIndex) {
                            parts = parts.toMutableList().also { it[index] = it[index + 1]; it[index + 1] = part }
                            status = null
                        }
                    })
                    SecondaryButton("הסר", onClick = {
                        parts = parts.filterNot { same(it, part) }
                        status = null
                    })
                }
            }
        } else {
            Text("כרגע נבחר אוטומטית המקור הגדול ביותר.", color = Muted, fontSize = 14.sp)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            PrimaryButton(if (saving) "שומר..." else "שמור מקור", enabled = !saving && parts.isNotEmpty()) {
                if (parts.isEmpty()) {
                    error = "צריך לבחור לפחות מקור אחד."
                    return@PrimaryButton
                }
                saving = true
                error = null
                scope.launch {
                    val ok = withContext(Dispatchers.IO) {
                        runCatching {
                            api.saveBinding(mediaType, tmdbId, if (mediaType == "tv") season else 0, if (mediaType == "tv") episode else 0, parts)
                        }.isSuccess
                    }
                    saving = false
                    if (ok) {
                        bound = true
                        status = if (parts.size > 1) "החלקים נשמרו, והניגון יהיה כסרט אחד." else "המקור המדויק נשמר."
                        onSaved()
                    } else {
                        error = "לא הצלחנו לשמור את המקור."
                    }
                }
            }
            SecondaryButton("חזרה לאוטומטי") {
                saving = true
                scope.launch {
                    val ok = withContext(Dispatchers.IO) {
                        runCatching { api.clearBinding(mediaType, tmdbId, if (mediaType == "tv") season else 0, if (mediaType == "tv") episode else 0) }.isSuccess
                    }
                    saving = false
                    if (ok) {
                        parts = emptyList()
                        bound = false
                        status = "חזרנו לבחירה האוטומטית."
                        onSaved()
                    } else {
                        error = "לא הצלחנו לאפס את המקור."
                    }
                }
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            BasicTextField(
                value = query,
                onValueChange = { query = it },
                singleLine = true,
                textStyle = TextStyle(color = Color.White, fontSize = 15.sp, fontFamily = Ploni),
                cursorBrush = SolidColor(Color.White),
                decorationBox = { inner ->
                    androidx.compose.foundation.layout.Box {
                        if (query.isEmpty()) Text("חיפוש קובץ לפי שם", color = Color(0xFF8C8C8C), fontSize = 15.sp)
                        inner()
                    }
                },
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(4.dp))
                    .background(Color.Black.copy(alpha = 0.4f))
                    .padding(horizontal = 12.dp, vertical = 10.dp),
            )
            SecondaryButton("חפש") { scope.launch { load(query.trim().ifBlank { null }) } }
        }
        if (loading) Text("טוען מקורות...", color = Muted, fontSize = 14.sp)
        error?.let { Text(it, color = ErrorText, fontSize = 14.sp) }
        status?.let { Text(it, color = Muted, fontSize = 14.sp) }
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            options.take(24).forEach { option ->
                val selected = parts.any { same(it, option) }
                FocusSurface(onClick = {
                    if (!selected) {
                        parts = parts + option
                        status = null
                    }
                }, modifier = Modifier.fillMaxWidth()) {
                    Row(
                        Modifier.fillMaxWidth().background(Color.Black.copy(alpha = 0.25f)).padding(10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(option.label(), color = Color.White, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text(
                                buildString {
                                    append("${option.sourceTitle.orEmpty()} · ${qualityLabel(option.quality)} · ${formatBytes(option.sizeBytes)}")
                                    if (option.matched) append(" · מותאם")
                                },
                                color = Color(0xFF8C8C8C),
                                fontSize = 12.sp,
                            )
                        }
                        Text(if (selected) "נבחר" else "הוסף", color = Muted, fontSize = 13.sp)
                    }
                }
            }
        }
    }
}

@Composable
fun SubtitleSettings(
    api: Api,
    mediaType: String,
    tmdbId: Int,
    season: Int,
    episode: Int,
    compact: Boolean = false,
    onChanged: () -> Unit = {},
) {
    val context = LocalContext.current
    val prefs = remember { Prefs(context) }
    val playbackScope = episode > 0 || mediaType == "movie"
    val seasonScope = mediaType == "tv" && season > 0 && episode == 0
    var enabled by remember { mutableStateOf(true) }
    var language by remember { mutableStateOf(prefs.language()) }
    var size by remember { mutableStateOf(prefs.sizeId()) }
    var offset by remember { mutableStateOf(0.0) }
    var files by remember { mutableStateOf<List<SubtitleOption>>(emptyList()) }
    var selectedFile by remember { mutableStateOf("auto") }
    var filesLoading by remember { mutableStateOf(false) }
    var filesError by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    fun sync() {
        language = prefs.language()
        size = prefs.sizeId()
        enabled = if (playbackScope) prefs.episodeEnabled(mediaType, tmdbId, season, episode) else prefs.titleEnabled(mediaType, tmdbId)
        offset = when {
            playbackScope -> prefs.playbackOffset(mediaType, tmdbId, season, episode)
            seasonScope -> prefs.seasonOffset(tmdbId, season)
            else -> prefs.titleOffset(mediaType, tmdbId)
        }
    }

    LaunchedEffect(mediaType, tmdbId, season, episode) { sync() }

    LaunchedEffect(mediaType, tmdbId, season, episode, language, playbackScope) {
        if (!playbackScope) {
            files = emptyList()
            selectedFile = "auto"
            return@LaunchedEffect
        }
        filesLoading = true
        filesError = null
        val payload = withContext(Dispatchers.IO) {
            runCatching { api.subtitleOptions(mediaType, tmdbId, language, season, episode) }.getOrNull()
        }
        filesLoading = false
        if (payload == null) {
            filesError = "לא הצלחנו לטעון את קבצי הכתוביות."
        } else {
            files = payload.items
            selectedFile = payload.selectedId ?: "auto"
        }
    }

    fun choose(option: SubtitleOption?) {
        scope.launch {
            filesError = null
            val ok = withContext(Dispatchers.IO) {
                runCatching {
                    if (option == null) {
                        api.clearSubtitleBinding(mediaType, tmdbId, language, season, episode)
                    } else {
                        api.saveSubtitleBinding(mediaType, tmdbId, season, episode, language, option.provider, option.subtitleId)
                    }
                }.isSuccess
            }
            if (ok) {
                selectedFile = option?.id ?: "auto"
                onChanged()
            } else {
                filesError = "לא הצלחנו לשמור את קובץ הכתוביות."
            }
        }
    }

    fun saveOffset(next: Double) {
        offset = when {
            playbackScope -> prefs.setPlaybackOffset(mediaType, tmdbId, season, episode, next)
            seasonScope -> prefs.setSeasonOffset(tmdbId, season, next)
            else -> prefs.setTitleOffset(mediaType, tmdbId, next)
        }
        onChanged()
    }

    val offsetHint = when {
        playbackScope && mediaType == "movie" -> "הקיזוז נשמר לסרט הזה בלבד."
        playbackScope -> "הקיזוז נשמר לפרק הזה בלבד."
        seasonScope -> "הקיזוז נשמר לעונה הזו, אלא אם שינית פרק."
        mediaType == "movie" -> "הקיזוז נשמר לסרט הזה."
        else -> "הקיזוז נשמר לסדרה הזו, אלא אם שינית עונה או פרק."
    }

    Column(verticalArrangement = Arrangement.spacedBy(if (compact) 12.dp else 18.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("כתוביות", color = Color.White, fontWeight = FontWeight.SemiBold, fontFamily = Almoni, fontSize = 17.sp)
                Text(
                    if (playbackScope) "אפשר לכבות אם הטקסט כבר מוטמע בווידאו." else "חל על הסדרה או הסרט, אלא אם שינית פרק.",
                    color = Muted,
                    fontSize = 14.sp,
                )
            }
            if (enabled) {
                PrimaryButton("פעילות") {
                    if (playbackScope) prefs.setEpisodeEnabled(mediaType, tmdbId, season, episode, false)
                    else prefs.setTitleEnabled(mediaType, tmdbId, false)
                    enabled = false
                    onChanged()
                }
            } else {
                SecondaryButton("כבויות") {
                    if (playbackScope) prefs.setEpisodeEnabled(mediaType, tmdbId, season, episode, true)
                    else prefs.setTitleEnabled(mediaType, tmdbId, true)
                    enabled = true
                    onChanged()
                }
            }
        }

        if (playbackScope) {
            Text("בחר קובץ כתוביות", color = Muted, fontSize = 14.sp)
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                SubtitleFileRow("בחירה אוטומטית", selectedFile == "auto") { choose(null) }
                files.take(16).forEach { option ->
                    val label = buildString {
                        append(option.releaseName ?: option.id)
                        if (option.automatic) append(" · אוטומטי")
                        if (!option.matched) append(" · ייתכן שלא תואם")
                    }
                    SubtitleFileRow(label, selectedFile == option.id) { choose(option) }
                }
            }
            if (filesLoading) Text("טוען קבצי כתוביות...", color = Muted, fontSize = 14.sp)
            filesError?.let { Text(it, color = ErrorText, fontSize = 14.sp) }
        }

        Text("שפה · חל על כל האתר", color = Muted, fontSize = 14.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SubtitleCatalog.languages.forEach { item ->
                SecondaryButton(item.label, selected = language == item.code) {
                    prefs.setLanguage(item.code)
                    language = item.code
                    onChanged()
                }
            }
        }

        Text("גודל · חל על כל האתר", color = Muted, fontSize = 14.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            SubtitleCatalog.sizes.forEach { item ->
                SecondaryButton(item.label, selected = size == item.id) {
                    prefs.setSize(item.id)
                    size = item.id
                    onChanged()
                }
            }
        }

        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("קיזוז זמן", color = Muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
            Text(Prefs.formatOffset(offset), color = Color.White, fontWeight = FontWeight.SemiBold)
        }
        Text(offsetHint, color = Muted, fontSize = 14.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf(-5.0, -1.0, -0.5, -0.1, 0.1, 0.5, 1.0, 5.0).forEach { delta ->
                SecondaryButton(if (delta > 0) "+$delta" else "$delta") { saveOffset(offset + delta) }
            }
        }
        SecondaryButton("איפוס קיזוז") { saveOffset(0.0) }
        Spacer(Modifier.height(4.dp))
    }
}

@Composable
private fun SubtitleFileRow(label: String, selected: Boolean, onClick: () -> Unit) {
    FocusSurface(onClick = onClick, modifier = Modifier.fillMaxWidth()) { focused ->
        Row(
            Modifier
                .fillMaxWidth()
                .background(if (selected) Color.White.copy(alpha = 0.14f) else if (focused) Color.White.copy(alpha = 0.08f) else Color.Black.copy(alpha = 0.25f))
                .padding(horizontal = 12.dp, vertical = 8.dp),
        ) {
            Text(label, color = Color.White, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            if (selected) Text("נבחר", color = Muted, fontSize = 13.sp)
        }
    }
}
