package tv.bitv.app.data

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
        .readTimeout(60, TimeUnit.SECONDS)
        .build()

    fun health(): Boolean {
        val json = get("/api/health")
        return json.optBoolean("ok")
    }

    fun tvUpdate(): TvUpdate {
        val json = get("/api/app/tv")
        return TvUpdate(
            available = json.optBoolean("available"),
            versionCode = json.optInt("version_code"),
            versionName = json.optString("version_name"),
            apkPath = json.optString("apk_path"),
        )
    }

    fun absoluteUrl(path: String): String = if (path.startsWith("http")) path else "$baseUrl$path"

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
                    stillUrl = item.optString("still_url").ifBlank { null },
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
        val body = JSONObject()
            .put("season", season)
            .put("episode", episode)
            .put("parts", array)
            .toString()
            .toRequestBody("application/json".toMediaType())
        val request = Request.Builder().url("$baseUrl/api/titles/$mediaType/$tmdbId/binding").put(body).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("HTTP ${response.code}")
        }
    }

    fun clearBinding(mediaType: String, tmdbId: Int, season: Int = 0, episode: Int = 0) {
        val request = Request.Builder()
            .url("$baseUrl/api/titles/$mediaType/$tmdbId/binding?season=$season&episode=$episode")
            .delete()
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("HTTP ${response.code}")
        }
    }

    fun playbackUrl(source: SourceHit): String = "$baseUrl${source.playbackPath}"

    fun subtitleUrl(mediaType: String, tmdbId: Int, season: Int, episode: Int, language: String): String {
        return "$baseUrl/api/subtitles?media_type=$mediaType&tmdb_id=$tmdbId&language=$language&season=$season&episode=$episode"
    }

    fun subtitleText(mediaType: String, tmdbId: Int, season: Int, episode: Int, language: String): String {
        return getText(subtitleUrl(mediaType, tmdbId, season, episode, language))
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
        val body = JSONObject()
            .put("media_type", mediaType)
            .put("tmdb_id", tmdbId)
            .put("season", season)
            .put("episode", episode)
            .put("language", language)
            .put("provider", provider)
            .put("subtitle_id", subtitleId)
            .toString()
            .toRequestBody("application/json".toMediaType())
        val request = Request.Builder().url("$baseUrl/api/subtitles/binding").put(body).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("HTTP ${response.code}")
        }
    }

    fun clearSubtitleBinding(mediaType: String, tmdbId: Int, language: String, season: Int, episode: Int) {
        val request = Request.Builder()
            .url("$baseUrl/api/subtitles/binding?media_type=$mediaType&tmdb_id=$tmdbId&language=$language&season=$season&episode=$episode")
            .delete()
            .build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("HTTP ${response.code}")
        }
    }

    fun progress(mediaType: String, tmdbId: Int, season: Int, episode: Int): JSONObject? {
        val json = get("/api/progress?media_type=$mediaType&tmdb_id=$tmdbId&season=$season&episode=$episode")
        return json.optJSONObject("progress")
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
        val body = JSONObject()
            .put("media_type", mediaType)
            .put("tmdb_id", tmdbId)
            .put("season", season)
            .put("episode", episode)
            .put("position_seconds", position)
            .put("duration_seconds", duration)
            .put("completed", completed)
            .toString()
            .toRequestBody("application/json".toMediaType())
        val request = Request.Builder().url("$baseUrl/api/progress").post(body).build()
        client.newCall(request).execute().close()
    }

    private fun get(path: String): JSONObject = JSONObject(getText(path))

    private fun getText(path: String): String {
        val request = Request.Builder().url(if (path.startsWith("http")) path else "$baseUrl$path").get().build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) error("HTTP ${response.code}")
            return response.body?.string().orEmpty()
        }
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

private fun JSONArray?.orEmpty(): JSONArray = this ?: JSONArray()

private fun <T> JSONArray.mapObjects(block: (JSONObject) -> T): List<T> {
    return (0 until length()).map { block(getJSONObject(it)) }
}

private fun JSONObject.optIntOrNull(key: String): Int? {
    return if (isNull(key)) null else optInt(key)
}
