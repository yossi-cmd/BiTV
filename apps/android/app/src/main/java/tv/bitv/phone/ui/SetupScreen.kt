package tv.bitv.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import tv.bitv.phone.data.Api
import tv.bitv.phone.data.Prefs
import tv.bitv.phone.data.SetupState
import tv.bitv.phone.data.TelegramDialog

@Composable
fun SetupScreen(api: Api, onReady: () -> Unit) {
    var setup by remember { mutableStateOf<SetupState?>(null) }
    var message by remember { mutableStateOf<String?>(null) }
    var keys by remember {
        mutableStateOf(
            mutableMapOf(
                "TELEGRAM_API_ID" to "",
                "TELEGRAM_API_HASH" to "",
                "TMDB_READ_TOKEN" to "",
                "GEMINI_API_KEY" to "",
                "GEMINI_MODEL" to "gemini-3.5-flash-lite",
                "OPENSUBTITLES_API_KEY" to "",
                "SUBDL_API_KEY" to "",
                "WYZIE_API_KEY" to "",
            ),
        )
    }
    var phone by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var needsPassword by remember { mutableStateOf(false) }
    var codeSent by remember { mutableStateOf(false) }
    var dialogs by remember { mutableStateOf<List<TelegramDialog>>(emptyList()) }
    var selected by remember { mutableStateOf<Set<String>>(emptySet()) }
    var mapped by remember { mutableStateOf<Set<String>>(emptySet()) }
    var intervalHours by remember { mutableStateOf(6) }
    var mapStatus by remember { mutableStateOf<String?>(null) }
    var mapRunning by remember { mutableStateOf(false) }
    var mapQuery by remember { mutableStateOf("") }
    var mapFilter by remember { mutableStateOf("all") }
    var mapFiles by remember { mutableStateOf<List<JSONObject>>(emptyList()) }
    var mapFileTotal by remember { mutableStateOf(0) }
    var sourceQuery by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()

    fun refresh() {
        scope.launch {
            val result = withContext(Dispatchers.IO) { runCatching { api.setup() } }
            result.onSuccess {
                setup = it
                if (it.geminiModel.isNotBlank()) keys = keys.toMutableMap().also { map -> map["GEMINI_MODEL"] = it.geminiModel }
                selected = it.sources.toSet()
            }.onFailure { message = it.message }
        }
    }

    LaunchedEffect(api) { refresh() }

    val state = setup
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(PagePadding)
            .padding(bottom = 104.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        BrandWordmark()
        Text("הגדרות", color = Color.White, fontSize = 28.sp, fontWeight = FontWeight.Black)
        Text("המפתחות נשמרים רק בטלפון הזה. אם שדה סודי נשאר ריק, הערך השמור לא משתנה.", color = Muted, fontSize = 14.sp)

        Section("מפתחות") {
            SecretField("Telegram API ID", keys["TELEGRAM_API_ID"].orEmpty(), state?.secrets?.get("TELEGRAM_API_ID") == true) {
                keys = keys.toMutableMap().also { map -> map["TELEGRAM_API_ID"] = it }
            }
            SecretField("Telegram API Hash", keys["TELEGRAM_API_HASH"].orEmpty(), state?.secrets?.get("TELEGRAM_API_HASH") == true, secret = true) {
                keys = keys.toMutableMap().also { map -> map["TELEGRAM_API_HASH"] = it }
            }
            SecretField("TMDB Read Token", keys["TMDB_READ_TOKEN"].orEmpty(), state?.secrets?.get("TMDB_READ_TOKEN") == true, secret = true) {
                keys = keys.toMutableMap().also { map -> map["TMDB_READ_TOKEN"] = it }
            }
            SecretField("Gemini API Key", keys["GEMINI_API_KEY"].orEmpty(), state?.secrets?.get("GEMINI_API_KEY") == true, secret = true) {
                keys = keys.toMutableMap().also { map -> map["GEMINI_API_KEY"] = it }
            }
            SecretField("Gemini Model", keys["GEMINI_MODEL"].orEmpty(), saved = false) {
                keys = keys.toMutableMap().also { map -> map["GEMINI_MODEL"] = it }
            }
            SecretField("OpenSubtitles Key", keys["OPENSUBTITLES_API_KEY"].orEmpty(), state?.secrets?.get("OPENSUBTITLES_API_KEY") == true, secret = true) {
                keys = keys.toMutableMap().also { map -> map["OPENSUBTITLES_API_KEY"] = it }
            }
            SecretField("SubDL Key", keys["SUBDL_API_KEY"].orEmpty(), state?.secrets?.get("SUBDL_API_KEY") == true, secret = true) {
                keys = keys.toMutableMap().also { map -> map["SUBDL_API_KEY"] = it }
            }
            SecretField("Wyzie Key", keys["WYZIE_API_KEY"].orEmpty(), state?.secrets?.get("WYZIE_API_KEY") == true, secret = true) {
                keys = keys.toMutableMap().also { map -> map["WYZIE_API_KEY"] = it }
            }
            PrimaryButton("שמור מפתחות") {
                scope.launch {
                    val result = withContext(Dispatchers.IO) { runCatching { api.saveKeys(keys) } }
                    result.onSuccess {
                        setup = it
                        message = "המפתחות נשמרו."
                    }.onFailure { message = it.message }
                }
            }
        }

        Section("טלגרם") {
            if (state?.telegramAuthorized == true) {
                Text("מחובר${state.telegramName?.let { " · $it" } ?: ""}", color = Color.White)
                SecondaryButton("התנתק") {
                    scope.launch {
                        withContext(Dispatchers.IO) { runCatching { api.logout() } }
                        refresh()
                    }
                }
            } else {
                SecretField("מספר טלפון", phone, saved = false) { phone = it }
                PrimaryButton("שלח קוד") {
                    scope.launch {
                        val result = withContext(Dispatchers.IO) { runCatching { api.sendPhone(phone) } }
                        result.onSuccess {
                            if (it.optBoolean("authorized")) {
                                message = "כבר מחוברים לטלגרם."
                                refresh()
                            } else {
                                codeSent = true
                                message = "הקוד נשלח לטלגרם."
                            }
                        }.onFailure { message = it.message }
                    }
                }
                if (codeSent) {
                    SecretField("קוד מטלגרם", code, saved = false) { code = it }
                    PrimaryButton("אשר קוד") {
                        scope.launch {
                            val result = withContext(Dispatchers.IO) { runCatching { api.sendCode(code) } }
                            result.onSuccess {
                                needsPassword = it.optBoolean("needs_password")
                                if (it.optBoolean("authorized")) {
                                    message = "ההתחברות הצליחה."
                                    refresh()
                                } else if (needsPassword) {
                                    message = "צריך סיסמת אימות דו-שלבי."
                                }
                            }.onFailure { message = it.message }
                        }
                    }
                }
                if (needsPassword) {
                    SecretField("סיסמת אימות דו-שלבי", password, saved = false, secret = true) { password = it }
                    PrimaryButton("אשר סיסמה") {
                        scope.launch {
                            val result = withContext(Dispatchers.IO) { runCatching { api.sendPassword(password) } }
                            result.onSuccess {
                                message = "ההתחברות הצליחה."
                                refresh()
                            }.onFailure { message = it.message }
                        }
                    }
                }
            }
        }

        Section("קבוצות וערוצים") {
            Text("סמן את המקורות שמהם האפליקציה תחפש סרטים וסדרות.", color = Muted, fontSize = 14.sp)
            SecondaryButton("טען רשימה מטלגרם") {
                scope.launch {
                    val result = withContext(Dispatchers.IO) { runCatching { api.listDialogs() } }
                    result.onSuccess {
                        dialogs = it.first
                        selected = it.second.ifEmpty { selected }
                        message = "נטענו ${it.first.size} מקורות."
                    }.onFailure { message = it.message }
                }
            }
            SecretField("חיפוש לפי שם", sourceQuery, saved = false) { sourceQuery = it }
            dialogs.filter { sourceQuery.isBlank() || it.title.contains(sourceQuery, ignoreCase = true) }.forEach { dialog ->
                val checked = dialog.enterAs in selected
                TouchSurface(
                    onClick = {
                        selected = if (checked) selected - dialog.enterAs else selected + dialog.enterAs
                    },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .background(if (checked) Color.White.copy(alpha = 0.12f) else Color.Black.copy(alpha = 0.25f))
                            .padding(10.dp),
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(dialog.title, color = Color.White, fontSize = 14.sp)
                            Text(
                                listOfNotNull(dialog.kind, dialog.username, if (dialog.noforwards) "מוגן" else null).joinToString(" · "),
                                color = Muted,
                                fontSize = 12.sp,
                            )
                        }
                        Text(if (checked) "נבחר" else "בחר", color = Muted, fontSize = 13.sp)
                    }
                }
            }
            if (selected.isNotEmpty() && dialogs.isEmpty()) {
                Text("שמורים: ${selected.joinToString()}", color = Muted, fontSize = 13.sp)
            }
            PrimaryButton("שמור בחירה") {
                scope.launch {
                    val result = withContext(Dispatchers.IO) { runCatching { api.saveSources(selected.toList()) } }
                    result.onSuccess {
                        message = "המקורות נשמרו."
                        refresh()
                    }.onFailure { message = it.message }
                }
            }
        }

        Section("מיפוי ערוץ") {
            Text(
                "אפשר למפות ערוץ פעם אחת. האפליקציה סורקת את קבצי הווידאו, מפרקת שם, עונה, פרק, שנה ואיכות, ומאמתת מול TMDB. אם המיפוי לא מוצא מקור, החיפוש הרגיל ממשיך לעבוד.",
                color = Muted,
                fontSize = 14.sp,
            )
            val mapChoices = dialogs.filter { it.enterAs in selected }.ifEmpty {
                selected.map { TelegramDialog(title = it, kind = "", enterAs = it, username = null, noforwards = false) }
            }
            mapChoices.forEach { dialog ->
                val checked = dialog.enterAs in mapped
                TouchSurface(
                    onClick = { mapped = if (checked) mapped - dialog.enterAs else mapped + dialog.enterAs },
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        Modifier
                            .fillMaxWidth()
                            .background(if (checked) Color.White.copy(alpha = 0.12f) else Color.Black.copy(alpha = 0.25f))
                            .padding(10.dp),
                    ) {
                        Text(dialog.title, color = Color.White, fontSize = 14.sp, modifier = Modifier.weight(1f))
                        Text(if (checked) "ממופה" else "מפה", color = Muted, fontSize = 13.sp)
                    }
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf(0 to "ידני", 1 to "כל שעה", 6 to "כל 6 שעות", 24 to "כל יום").forEach { (hours, label) ->
                    SecondaryButton(label, selected = intervalHours == hours) { intervalHours = hours }
                }
            }
            PrimaryButton("שמור מיפוי") {
                scope.launch {
                    val result = withContext(Dispatchers.IO) {
                        runCatching { api.saveChannelMap(mapped.toList(), intervalHours) }
                    }
                    result.onSuccess {
                        message = "הגדרות המיפוי נשמרו."
                        mapStatus = channelMapSummary(it)
                    }.onFailure { message = it.message }
                }
            }
            PrimaryButton(if (mapRunning) "המיפוי רץ" else "מפה עכשיו", enabled = !mapRunning && mapped.isNotEmpty()) {
                scope.launch {
                    val saved = withContext(Dispatchers.IO) {
                        runCatching { api.saveChannelMap(mapped.toList(), intervalHours) }
                    }
                    if (saved.isFailure) {
                        message = saved.exceptionOrNull()?.message
                        return@launch
                    }
                    val started = withContext(Dispatchers.IO) { runCatching { api.scanChannelMap(full = false) } }
                    started.onSuccess {
                        mapRunning = true
                        mapStatus = "המיפוי התחיל."
                    }.onFailure { message = it.message }
                }
            }
            SecondaryButton("מיפוי מחדש של כל הערוץ") {
                scope.launch {
                    val started = withContext(Dispatchers.IO) {
                        runCatching {
                            api.saveChannelMap(mapped.toList(), intervalHours)
                            api.scanChannelMap(full = true)
                        }
                    }
                    started.onSuccess {
                        mapRunning = true
                        mapStatus = "מיפוי מחדש התחיל."
                    }.onFailure { message = it.message }
                }
            }
            mapStatus?.let { Text(it, color = Soft, fontSize = 13.sp) }
            Text("תוצאות המיפוי", color = Color.White, fontSize = 15.sp, fontWeight = FontWeight.SemiBold)
            SecretField("חיפוש בקובץ או בשם שמופה", mapQuery, saved = false) { mapQuery = it }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("all" to "הכל", "mapped" to "ממופים", "rejected" to "לא הותאמו", "pending" to "ממתינים").forEach { (value, label) ->
                    SecondaryButton(label, selected = mapFilter == value) { mapFilter = value }
                }
            }
            SecondaryButton("הצג תוצאות") {
                scope.launch {
                    val result = withContext(Dispatchers.IO) { runCatching { api.channelMapFiles(mapQuery, mapFilter) } }
                    result.onSuccess {
                        mapFileTotal = it.optInt("total")
                        mapFiles = jsonObjects(it.optJSONArray("items"))
                    }.onFailure { message = it.message }
                }
            }
            if (mapFiles.isNotEmpty()) {
                Text("מוצגים ${mapFiles.size} מתוך $mapFileTotal", color = Muted, fontSize = 12.sp)
            }
            mapFiles.forEach { item ->
                Column(
                    Modifier
                        .fillMaxWidth()
                        .background(Color.Black.copy(alpha = 0.25f))
                        .padding(10.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Text(item.optString("file_name").ifBlank { "בלי שם קובץ" }, color = Color.White, fontSize = 13.sp)
                    Text(channelMapFileLine(item), color = Soft, fontSize = 12.sp)
                }
            }
            LaunchedEffect(mapRunning) {
                while (mapRunning) {
                    val result = withContext(Dispatchers.IO) { runCatching { api.channelMap() } }
                    result.onSuccess {
                        mapStatus = channelMapSummary(it)
                        mapRunning = it.optBoolean("running")
                        mapped = jsonStrings(it.optJSONArray("sources")).toSet().ifEmpty { mapped }
                        intervalHours = it.optInt("interval_hours", intervalHours)
                    }
                    if (mapRunning) kotlinx.coroutines.delay(1500)
                }
            }
            LaunchedEffect(Unit) {
                val result = withContext(Dispatchers.IO) { runCatching { api.channelMap() } }
                result.onSuccess {
                    mapped = jsonStrings(it.optJSONArray("sources")).toSet()
                    intervalHours = it.optInt("interval_hours", 6)
                    mapRunning = it.optBoolean("running")
                    mapStatus = channelMapSummary(it)
                }
            }
        }

        val setupContext = LocalContext.current
        val lastPlaybackError = remember { Prefs(setupContext).playbackError() }
        if (!lastPlaybackError.isNullOrBlank()) {
            Section("שגיאת הניגון האחרונה") {
                Text(lastPlaybackError, color = Soft, fontSize = 12.sp)
            }
        }

        message?.let { Text(it, color = Soft, fontSize = 14.sp) }
        if (state?.canWatch == true) {
            PrimaryButton("המשך לצפייה", onClick = onReady)
        } else {
            Text("כדי לצפות צריך מפתחות, חיבור לטלגרם, ובחירת מקורות.", color = Muted, fontSize = 14.sp)
        }
        Spacer(Modifier.height(12.dp))
    }
}

private fun jsonObjects(array: JSONArray?): List<JSONObject> {
    if (array == null) return emptyList()
    return (0 until array.length()).mapNotNull { array.optJSONObject(it) }
}

private fun channelMapFileLine(item: JSONObject): String {
    val pending = item.optString("mapped_at").isBlank() || item.optString("mapped_at") == "null"
    if (pending) return "עדיין לא מופה"
    if (!item.optBoolean("belongs")) return "לא הותאם לכותרת"
    val title = item.optString("tmdb_title").ifBlank { item.optString("parsed_title") }
    val season = item.optInt("season")
    val episode = item.optInt("episode")
    val episodeName = item.optString("episode_name")
    val place = if (season > 0 && episode > 0) "עונה $season פרק $episode" else "סרט"
    val quality = item.optString("quality").ifBlank { "unknown" }
    val matcher = if (item.optString("matcher") == "gemini") "Gemini" else "פירוק שם"
    val name = if (episodeName.isNotBlank() && episodeName != "null") " · $episodeName" else ""
    return "$title · $place$name · $quality · $matcher"
}

private fun jsonStrings(array: JSONArray?): List<String> {
    if (array == null) return emptyList()
    return (0 until array.length()).map { array.optString(it) }.filter { it.isNotBlank() }
}

private fun channelMapSummary(payload: JSONObject): String {
    val channels = payload.optJSONArray("channels") ?: return "עדיין אין מיפוי שמור."
    if (channels.length() == 0) return "עדיין אין מיפוי שמור."
    return (0 until channels.length()).joinToString("\n") { index ->
        val item = channels.optJSONObject(index) ?: JSONObject()
        val title = item.optString("title").ifBlank { item.optString("source_ref") }
        val status = when (item.optString("status")) {
            "scanning" -> "סורק"
            "updating" -> "מעדכן"
            "mapping" -> "ממפה"
            "ready" -> "מוכן"
            "error" -> "שגיאה"
            else -> item.optString("status")
        }
        val error = item.optString("error")
        val counts = "${item.optInt("mapped_count")} ממופים מתוך ${item.optInt("file_count")}"
        if (error.isNotBlank() && error != "null") "$title · $status · $counts · $error" else "$title · $status · $counts"
    }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(Elevated)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text(title, color = Color.White, fontWeight = FontWeight.SemiBold, fontSize = 18.sp)
        content()
    }
}

@Composable
private fun SecretField(
    label: String,
    value: String,
    saved: Boolean,
    secret: Boolean = false,
    onChange: (String) -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(if (saved) "$label · שמור" else label, color = Muted, fontSize = 13.sp)
        BasicTextField(
            value = value,
            onValueChange = onChange,
            singleLine = true,
            visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
            textStyle = TextStyle(color = Color.White, fontSize = 16.sp),
            cursorBrush = SolidColor(Color.White),
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(4.dp))
                .background(Color.Black.copy(alpha = 0.35f))
                .padding(12.dp),
        )
    }
}
