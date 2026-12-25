package tv.bitv.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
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
import tv.bitv.phone.data.Api
import tv.bitv.phone.data.Prefs
import tv.bitv.phone.data.SourceHit
import tv.bitv.phone.data.SubtitleCatalog
import tv.bitv.phone.data.SubtitleOption

@Composable
fun TitleSettingsSection(
    api: Api,
    mediaType: String,
    tmdbId: Int,
    season: Int? = null,
    episode: Int? = null,
    onSourcesChanged: () -> Unit = {},
) {
    var open by remember { mutableStateOf(false) }
    val canBindSource = mediaType == "movie" || (season != null && season > 0 && episode != null && episode > 0)
    Column(Modifier.fillMaxWidth().padding(horizontal = PagePadding, vertical = 16.dp)) {
        SecondaryButton(if (open) "סגור הגדרות" else "הגדרות") { open = !open }
        if (open) {
            Column(
                Modifier
                    .padding(top = 12.dp)
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(6.dp))
                    .background(Elevated)
                    .padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(20.dp),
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

    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("מקור מדויק", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
        if (parts.isNotEmpty()) {
            parts.forEachIndexed { index, part ->
                Column(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(4.dp)).background(Color.Black.copy(alpha = 0.3f)).padding(10.dp),
                ) {
                    Text("${index + 1}. ${part.label()}", color = Color.White, fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    Text("${part.sourceTitle.orEmpty()} · ${qualityLabel(part.quality)} · ${formatBytes(part.sizeBytes)}", color = Muted, fontSize = 12.sp)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) {
                        SecondaryButton("הסר") {
                            parts = parts.filterNot { same(it, part) }
                            status = null
                        }
                    }
                }
            }
        } else {
            Text("כרגע נבחר אוטומטית המקור הגדול ביותר.", color = Muted, fontSize = 13.sp)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            PrimaryButton(if (saving) "שומר..." else "שמור מקור", enabled = !saving && parts.isNotEmpty()) {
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
                        status = "המקור נשמר."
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
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            BasicTextField(
                value = query,
                onValueChange = { query = it },
                singleLine = true,
                textStyle = TextStyle(color = Color.White, fontSize = 15.sp),
                cursorBrush = SolidColor(Color.White),
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(4.dp))
                    .background(Color.Black.copy(alpha = 0.4f))
                    .padding(horizontal = 12.dp, vertical = 10.dp),
            )
            SecondaryButton("חפש") { scope.launch { load(query.trim().ifBlank { null }) } }
        }
        if (loading) Text("טוען מקורות...", color = Muted, fontSize = 13.sp)
        error?.let { Text(it, color = ErrorText, fontSize = 13.sp) }
        status?.let { Text(it, color = Muted, fontSize = 13.sp) }
        options.take(20).forEach { option ->
            val selected = parts.any { same(it, option) }
            TouchSurface(onClick = {
                if (!selected) {
                    parts = parts + option
                    status = null
                }
            }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.fillMaxWidth().background(Color.Black.copy(alpha = 0.25f)).padding(10.dp)) {
                    Text(option.label(), color = Color.White, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(
                        buildString {
                            append("${option.sourceTitle.orEmpty()} · ${qualityLabel(option.quality)} · ${formatBytes(option.sizeBytes)}")
                            if (option.matched) append(" · מותאם")
                            if (selected) append(" · נבחר")
                        },
                        color = Muted,
                        fontSize = 12.sp,
                    )
                }
            }
        }
        if (bound) Text("יש מקור שמור לכותר הזה.", color = Muted, fontSize = 12.sp)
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
        offset = if (playbackScope) prefs.playbackOffset(mediaType, tmdbId, season, episode) else prefs.titleOffset(mediaType, tmdbId)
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
                    if (option == null) api.clearSubtitleBinding(mediaType, tmdbId, language, season, episode)
                    else api.saveSubtitleBinding(mediaType, tmdbId, season, episode, language, option.provider, option.subtitleId)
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
        offset = if (playbackScope) prefs.setPlaybackOffset(mediaType, tmdbId, season, episode, next) else prefs.setTitleOffset(mediaType, tmdbId, next)
        onChanged()
    }

    Column(verticalArrangement = Arrangement.spacedBy(if (compact) 10.dp else 14.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("כתוביות", color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 16.sp, modifier = Modifier.weight(1f))
            if (enabled) {
                PrimaryButton("פעילות") {
                    if (playbackScope) prefs.setEpisodeEnabled(mediaType, tmdbId, season, episode, false) else prefs.setTitleEnabled(mediaType, tmdbId, false)
                    enabled = false
                    onChanged()
                }
            } else {
                SecondaryButton("כבויות") {
                    if (playbackScope) prefs.setEpisodeEnabled(mediaType, tmdbId, season, episode, true) else prefs.setTitleEnabled(mediaType, tmdbId, true)
                    enabled = true
                    onChanged()
                }
            }
        }
        if (playbackScope) {
            Text("בחר קובץ כתוביות", color = Muted, fontSize = 13.sp)
            SubtitleFileRow("בחירה אוטומטית", selectedFile == "auto") { choose(null) }
            files.take(12).forEach { option ->
                SubtitleFileRow(option.releaseName ?: option.id, selectedFile == option.id) { choose(option) }
            }
            if (filesLoading) Text("טוען קבצי כתוביות...", color = Muted, fontSize = 13.sp)
            filesError?.let { Text(it, color = ErrorText, fontSize = 13.sp) }
        }
        Text("שפה", color = Muted, fontSize = 13.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            SubtitleCatalog.languages.take(3).forEach { item ->
                SecondaryButton(item.label, selected = language == item.code) {
                    prefs.setLanguage(item.code)
                    language = item.code
                    onChanged()
                }
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            SubtitleCatalog.languages.drop(3).forEach { item ->
                SecondaryButton(item.label, selected = language == item.code) {
                    prefs.setLanguage(item.code)
                    language = item.code
                    onChanged()
                }
            }
        }
        Text("גודל", color = Muted, fontSize = 13.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            SubtitleCatalog.sizes.forEach { item ->
                SecondaryButton(item.label, selected = size == item.id) {
                    prefs.setSize(item.id)
                    size = item.id
                    onChanged()
                }
            }
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text("קיזוז זמן", color = Muted, fontSize = 13.sp, modifier = Modifier.weight(1f))
            Text(Prefs.formatOffset(offset), color = Color.White, fontWeight = FontWeight.SemiBold)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf(-1.0, -0.5, 0.5, 1.0).forEach { delta ->
                SecondaryButton(if (delta > 0) "+$delta" else "$delta") { saveOffset(offset + delta) }
            }
        }
        SecondaryButton("איפוס קיזוז") { saveOffset(0.0) }
    }
}

@Composable
private fun SubtitleFileRow(label: String, selected: Boolean, onClick: () -> Unit) {
    TouchSurface(onClick = onClick, modifier = Modifier.fillMaxWidth()) {
        Row(
            Modifier
                .fillMaxWidth()
                .background(if (selected) Color.White.copy(alpha = 0.14f) else Color.Black.copy(alpha = 0.25f))
                .padding(horizontal = 12.dp, vertical = 8.dp),
        ) {
            Text(label, color = Color.White, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            if (selected) Text("נבחר", color = Muted, fontSize = 12.sp)
        }
    }
}
