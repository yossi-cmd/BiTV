package tv.bitv.phone.data

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

class Api(private val baseUrl: String) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(180, TimeUnit.SECONDS)
        .callTimeout(180, TimeUnit.SECONDS)
        .build()

    fun health(): JSONObject = get("/api/health")

    fun setup(): SetupState {
        val json = get("/api/setup")
        return setupState(json)
    }

    fun saveKeys(values: Map<String, String>): SetupState {
        val body = JSONObject()
        values.forEach { (key, value) -> body.put(key, value) }
        return setupState(put("/api/setup/keys", body))
    }

    fun sendPhone(phone: String): JSONObject = post("/api/setup/telegram/phone", JSONObject().put("phone", phone))

    fun sendCode(code: String): JSONObject = post("/api/setup/telegram/code", JSONObject().put("code", code))

    fun sendPassword(password: String): JSONObject = post("/api/setup/telegram/password", JSONObject().put("password", password))

    fun logout(): JSONObject = post("/api/setup/telegram/logout", JSONObject())

    fun listDialogs(): Pair<List<TelegramDialog>, Set<String>> {
        val json = get("/api/setup/sources")
        val selected = json.optJSONArray("selected").orEmpty().let { array ->
            (0 until array.length()).map { array.optString(it) }.filter { it.isNotBlank() }.toSet()
        }
        val items = json.optJSONArray("items").orEmpty().mapObjects { item ->
            TelegramDialog(
                title = item.optString("title"),
                kind = item.optString("kind"),
                enterAs = item.optString("enter_as"),
                username = item.optString("username").ifBlank { null },
                noforwards = item.optBoolean("noforwards"),
            )
        }
        return items to selected
    }

    fun channelMap(): JSONObject = get("/api/channel-map")

    fun channelMapFiles(query: String, status: String): JSONObject {
        val encoded = java.net.URLEncoder.encode(query, "UTF-8")
        return get("/api/channel-map/files?q=$encoded&status=$status&limit=40")
    }

    fun saveChannelMap(sources: List<String>, intervalHours: Int): JSONObject {
        val array = JSONArray()
        sources.forEach { array.put(it) }
        return put(
            "/api/channel-map",
            JSONObject().put("sources", array).put("interval_hours", intervalHours),
        )
    }

    fun scanChannelMap(full: Boolean = false): JSONObject =
        post("/api/channel-map/scan", JSONObject().put("full", full))

    fun saveSources(sources: List<String>): SetupState {
        val array = JSONArray()
        sources.forEach { array.put(it) }
        val json = put("/api/setup/sources", JSONObject().put("sources", array))
        return SetupState(
            ready = json.optJSONObject("settings")?.optBoolean("ready") ?: false,
            secrets = emptyMap(),
            geminiModel = json.optJSONObject("settings")?.optString("gemini_model").orEmpty(),
            sources = json.optJSONObject("settings")?.optJSONArray("telegram_sources").orEmpty().let { values ->
                (0 until values.length()).map { values.optString(it) }
            },
            telegramAuthorized = false,
            telegramName = null,
        )
    }

    fun continueWatching(): List<TitleCard> {
        val json = get("/api/continue")
        return json.optJSONArray("items").orEmpty().mapObjects { item ->
            titleCard(item).copy(
                subtitle = item.optString("label").ifBlank { null },
                season = item.optInt("season"),
                episode = item.optInt("episode"),
                positionSeconds = item.optDouble("position_seconds"),
            )
        }
    }

    fun person(personId: Int): PersonDetails {
        val json = get("/api/people/$personId")
        return PersonDetails(
            id = json.optInt("id"),
            name = json.optString("name"),
            biography = json.optString("biography").ifBlank { null },
            profileUrl = json.optString("profile_url").ifBlank { null },
            credits = json.optJSONArray("credits").orEmpty().mapObjects(::titleCard),
        )
    }

    fun home(): HomeData {
        val json = get("/api/home")
        val rows = json.optJSONArray("rows").orEmpty().mapObjects { row ->
            HomeRow(
                id = row.optString("id"),
                title = row.optString("title"),
                items = row.optJSONArray("items").orEmpty().mapObjects(::titleCard),
            )
        }
        return HomeData(hero = json.optJSONObject("hero")?.let(::titleCard), rows = rows)
    }

    fun search(query: String): List<TitleCard> {
        val json = get("/api/search?q=${java.net.URLEncoder.encode(query, "UTF-8")}&mode=fast")
        return json.optJSONArray("results").orEmpty().mapObjects(::titleCard)
    }

    fun title(mediaType: String, tmdbId: Int): TitleDetails {
        return titleDetails(get("/api/titles/$mediaType/$tmdbId"))
    }

    fun season(tmdbId: Int, season: Int): SeasonDetails {
        val json = get("/api/titles/tv/$tmdbId/seasons/$season")
        val seasonJson = json.getJSONObject("season")
        val episodes = seasonJson.optJSONObject("payload")
            ?.optJSONArray("episodes")
            .orEmpty()
            .mapObjects { item ->
                Episode(
                    episodeNumber = item.optInt("episode_number"),
                    name = item.optString("name"),
                    overview = item.optString("overview").ifBlank { null },
                    stillUrl = item.optString("still_url").ifBlank { null }
                        ?: item.optString("still_path").takeIf { it.isNotBlank() }?.let { "https://image.tmdb.org/t/p/w500$it" },
                )
            }
        return SeasonDetails(
            show = titleDetails(json.getJSONObject("show")),
            name = seasonJson.optString("name"),
            posterUrl = seasonJson.optString("poster_url").ifBlank { null },
            episodes = episodes,
        )
    }

    fun nextEpisode(tmdbId: Int): NextEpisode {
        val json = get("/api/titles/tv/$tmdbId/next")
        return NextEpisode(
            season = json.optInt("season"),
            episode = json.optInt("episode"),
            started = json.optBoolean("started"),
        )
    }

    fun followingEpisode(tmdbId: Int, season: Int, episode: Int): NextEpisode {
        val json = get("/api/titles/tv/$tmdbId/following?season=$season&episode=$episode")
        return NextEpisode(
            season = json.optInt("season"),
            episode = json.optInt("episode"),
            started = true,
            seriesCompleted = json.optBoolean("series_completed"),
        )
    }

    fun sources(mediaType: String, tmdbId: Int, season: Int? = null, episode: Int? = null): SourcesPayload {
        val params = buildList {
            if (season != null) add("season=$season")
            if (episode != null) add("episode=$episode")
        }.joinToString("&")
        val suffix = if (params.isBlank()) "" else "?$params"
        val json = get("/api/titles/$mediaType/$tmdbId/sources$suffix")
        val playbackJson = json.optJSONObject("playback")
        return SourcesPayload(
            sources = json.optJSONArray("sources").orEmpty().mapObjects(::sourceHit),
            groups = json.optJSONArray("groups").orEmpty().mapObjects { group ->
                SourceGroup(
                    season = group.optIntOrNull("season"),
                    episode = group.optIntOrNull("episode"),
                    qualities = group.optJSONArray("qualities").orEmpty().mapObjects { quality ->
                        QualityGroup(
                            quality = quality.optString("quality"),
                            sources = quality.optJSONArray("sources").orEmpty().mapObjects(::sourceHit),
                        )
                    },
                )
            },
            playback = PlaybackPlan(
                bound = playbackJson?.optBoolean("bound") ?: false,
                parts = playbackJson?.optJSONArray("parts").orEmpty().mapObjects(::sourceHit),
            ),
            bindingParts = json.optJSONObject("binding")?.optJSONArray("parts").orEmpty().mapObjects(::sourceHit),
        )
    }

    fun seasonBindings(tmdbId: Int, season: Int): Map<Int, List<SourceHit>> {
        val json = get("/api/titles/tv/$tmdbId/bindings?season=$season")
        return json.optJSONArray("items").orEmpty().mapObjects { item ->
            item.optInt("episode") to item.optJSONArray("parts").orEmpty().mapObjects(::sourceHit)
        }.toMap()
    }

    fun sourceOptions(mediaType: String, tmdbId: Int, season: Int? = null, episode: Int? = null, query: String? = null): SourceOptionsPayload {
        val params = buildList {
            if (season != null) add("season=$season")
            if (episode != null) add("episode=$episode")
            if (!query.isNullOrBlank()) add("q=${java.net.URLEncoder.encode(query, "UTF-8")}")
        }.joinToString("&")
        val suffix = if (params.isBlank()) "" else "?$params"
        val json = get("/api/titles/$mediaType/$tmdbId/source-options$suffix")
        return SourceOptionsPayload(
            options = json.optJSONArray("options").orEmpty().mapObjects(::sourceHit),
            bindingParts = json.optJSONObject("binding")?.optJSONArray("parts").orEmpty().mapObjects(::sourceHit),
        )
    }

    fun saveBinding(mediaType: String, tmdbId: Int, season: Int, episode: Int, parts: List<SourceHit>) {
        val array = JSONArray()
        parts.forEach { part ->
            array.put(
                JSONObject()
                    .put("source_key", part.sourceKey)
                    .put("message_id", part.messageId)
                    .put("file_name", part.fileName)
                    .put("source_title", part.sourceTitle)
                    .put("quality", part.quality)
                    .put("size_bytes", part.sizeBytes),
            )
        }
        put(
            "/api/titles/$mediaType/$tmdbId/binding",
            JSONObject()
                .put("season", season)
                .put("episode", episode)
                .put("parts", array),
        )
    }

    fun clearBinding(mediaType: String, tmdbId: Int, season: Int = 0, episode: Int = 0) {
        delete("/api/titles/$mediaType/$tmdbId/binding?season=$season&episode=$episode")
    }

    fun playbackUrl(source: SourceHit): String = "$baseUrl${source.playbackPath}"

    fun subtitleText(mediaType: String, tmdbId: Int, season: Int, episode: Int, language: String): String {
        return getText("/api/subtitles?media_type=$mediaType&tmdb_id=$tmdbId&language=$language&season=$season&episode=$episode")
    }

    fun subtitleOptions(mediaType: String, tmdbId: Int, language: String, season: Int, episode: Int): SubtitleOptionsPayload {
        val json = get(
            "/api/subtitles/options?media_type=$mediaType&tmdb_id=$tmdbId&language=$language&season=$season&episode=$episode",
        )
        return SubtitleOptionsPayload(
            items = json.optJSONArray("items").orEmpty().mapObjects { item ->
                SubtitleOption(
                    id = item.optString("id"),
                    provider = item.optString("provider"),
                    subtitleId = item.optString("subtitle_id"),
                    releaseName = item.optString("release_name").ifBlank { null },
                    matched = item.optBoolean("matched", true),
                    automatic = item.optBoolean("automatic"),
                )
            },
            selectedId = json.optJSONObject("selected")?.optString("id")?.ifBlank { null },
        )
    }

    fun saveSubtitleBinding(
        mediaType: String,
        tmdbId: Int,
        season: Int,
        episode: Int,
        language: String,
        provider: String,
        subtitleId: String,
    ) {
        put(
            "/api/subtitles/binding",
            JSONObject()
                .put("media_type", mediaType)
                .put("tmdb_id", tmdbId)
                .put("season", season)
                .put("episode", episode)
                .put("language", language)
                .put("provider", provider)
                .put("subtitle_id", subtitleId),
        )
    }

    fun clearSubtitleBinding(mediaType: String, tmdbId: Int, language: String, season: Int, episode: Int) {
        delete("/api/subtitles/binding?media_type=$mediaType&tmdb_id=$tmdbId&language=$language&season=$season&episode=$episode")
    }

    fun progress(mediaType: String, tmdbId: Int, season: Int, episode: Int): JSONObject? {
        val json = get("/api/progress?media_type=$mediaType&tmdb_id=$tmdbId&season=$season&episode=$episode")
        return json.optJSONObject("progress")
    }

    fun playbackLog(): String {
        return runCatching { get("/api/playback-log").optString("log") }.getOrDefault("")
    }

    fun probePlayback(url: String): String {
        val request = Request.Builder().url(url).header("Range", "bytes=0-64").get().build()
        client.newCall(request).execute().use { response ->
            val type = response.header("Content-Type").orEmpty()
            val body = response.body?.bytes() ?: ByteArray(0)
            val preview = if (type.contains("json") || type.startsWith("text")) {
                body.toString(Charsets.UTF_8).take(400)
            } else {
                "bytes=${body.size}"
            }
            return "HTTP ${response.code} $type $preview"
        }
    }

    fun saveProgress(
        mediaType: String,
        tmdbId: Int,
        season: Int,
        episode: Int,
        position: Double,
        duration: Double,
        completed: Boolean,
    ) {
        post(
            "/api/progress",
            JSONObject()
                .put("media_type", mediaType)
                .put("tmdb_id", tmdbId)
                .put("season", season)
                .put("episode", episode)
                .put("position_seconds", position)
                .put("duration_seconds", duration)
                .put("completed", completed),
        )
    }

    private fun setupState(json: JSONObject): SetupState {
        val settings = json.optJSONObject("settings") ?: JSONObject()
        val secretsJson = settings.optJSONObject("secrets") ?: JSONObject()
        val secrets = secretsJson.keys().asSequence().associateWith { secretsJson.optBoolean(it) }
        val telegram = json.optJSONObject("telegram") ?: JSONObject()
        val user = telegram.optJSONObject("user")
        return SetupState(
            ready = settings.optBoolean("ready"),
            secrets = secrets,
            geminiModel = settings.optString("gemini_model"),
            sources = settings.optJSONArray("telegram_sources").orEmpty().let { values ->
                (0 until values.length()).map { values.optString(it) }
            },
            telegramAuthorized = telegram.optBoolean("authorized"),
            telegramName = user?.optString("first_name")?.ifBlank { user.optString("username") },
        )
    }

    private fun get(path: String): JSONObject = JSONObject(getText(path))

    private fun getText(path: String): String {
        val request = Request.Builder().url(if (path.startsWith("http")) path else "$baseUrl$path").get().build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) error(detail(text, response.code))
            return text
        }
    }

    private fun post(path: String, body: JSONObject): JSONObject {
        val request = Request.Builder()
            .url("$baseUrl$path")
            .post(body.toString().toRequestBody("application/json".toMediaType()))
            .build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) error(detail(text, response.code))
            return if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }

    private fun put(path: String, body: JSONObject): JSONObject {
        val request = Request.Builder()
            .url("$baseUrl$path")
            .put(body.toString().toRequestBody("application/json".toMediaType()))
            .build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) error(detail(text, response.code))
            return if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }

    private fun delete(path: String) {
        val request = Request.Builder().url("$baseUrl$path").delete().build()
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) error(detail(text, response.code))
        }
    }

    private fun detail(text: String, code: Int): String {
        return runCatching { JSONObject(text).optString("detail") }.getOrNull()?.ifBlank { null } ?: "HTTP $code"
    }

    private fun titleCard(json: JSONObject) = TitleCard(
        mediaType = json.optString("media_type"),
        tmdbId = json.optInt("tmdb_id"),
        title = json.optString("title"),
        overview = json.optString("overview").ifBlank { null },
        posterUrl = json.optString("poster_url").ifBlank { null },
        backdropUrl = json.optString("backdrop_url").ifBlank { null },
    )

    private fun titleDetails(json: JSONObject): TitleDetails {
        val payload = json.optJSONObject("payload") ?: JSONObject()
        return TitleDetails(
            mediaType = json.optString("media_type"),
            tmdbId = json.optInt("tmdb_id"),
            title = json.optString("title"),
            overview = json.optString("overview").ifBlank { null },
            posterUrl = json.optString("poster_url").ifBlank { null },
            backdropUrl = json.optString("backdrop_url").ifBlank { null },
            seasons = payload.optJSONArray("seasons").orEmpty().mapObjects {
                SeasonSummary(it.optInt("season_number"), it.optString("name").ifBlank { null })
            },
            cast = payload.optJSONArray("cast").orEmpty().mapObjects {
                CastMember(
                    id = it.optIntOrNull("id"),
                    name = it.optString("name"),
                    character = it.optString("character").ifBlank { null },
                    profileUrl = it.optString("profile_url").ifBlank { null },
                )
            },
        )
    }

    private fun sourceHit(json: JSONObject) = SourceHit(
        sourceKey = json.optString("source_key"),
        messageId = json.optInt("message_id"),
        quality = json.optString("quality").ifBlank { null },
        season = json.optIntOrNull("season"),
        episode = json.optIntOrNull("episode"),
        playbackPath = json.optString("playback_path"),
        fileName = json.optString("file_name").ifBlank { null },
        sourceTitle = json.optString("source_title").ifBlank { null },
        sizeBytes = if (json.isNull("size_bytes")) null else json.optLong("size_bytes"),
        caption = json.optString("caption").ifBlank { null },
        matched = json.optBoolean("matched"),
    )
}

data class SetupState(
    val ready: Boolean,
    val secrets: Map<String, Boolean>,
    val geminiModel: String,
    val sources: List<String>,
    val telegramAuthorized: Boolean,
    val telegramName: String?,
) {
    val canWatch: Boolean get() = ready && telegramAuthorized && sources.isNotEmpty()
}

data class TelegramDialog(
    val title: String,
    val kind: String,
    val enterAs: String,
    val username: String?,
    val noforwards: Boolean,
)

private fun JSONArray?.orEmpty(): JSONArray = this ?: JSONArray()

private fun <T> JSONArray.mapObjects(block: (JSONObject) -> T): List<T> {
    return (0 until length()).map { block(getJSONObject(it)) }
}

private fun JSONObject.optIntOrNull(key: String): Int? {
    return if (isNull(key)) null else optInt(key)
}
