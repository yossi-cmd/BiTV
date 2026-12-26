package tv.bitv.phone.data

import android.content.Context
import kotlin.math.round

data class SubtitleLanguage(val code: String, val label: String)

data class SubtitleSize(val id: String, val label: String, val value: Float)

object SubtitleCatalog {
    val languages = listOf(
        SubtitleLanguage("he", "עברית"),
        SubtitleLanguage("en", "אנגלית"),
        SubtitleLanguage("ar", "ערבית"),
        SubtitleLanguage("ru", "רוסית"),
        SubtitleLanguage("es", "ספרדית"),
        SubtitleLanguage("fr", "צרפתית"),
    )
    val sizes = listOf(
        SubtitleSize("sm", "קטן", 0.9f),
        SubtitleSize("md", "בינוני", 1.15f),
        SubtitleSize("lg", "גדול", 1.5f),
        SubtitleSize("xl", "ענק", 1.9f),
    )
}

class Prefs(context: Context) {
    private val prefs = context.getSharedPreferences("bitv", Context.MODE_PRIVATE)

    fun language(): String {
        val value = prefs.getString(LANGUAGE_KEY, "he")
        return if (SubtitleCatalog.languages.any { it.code == value }) value!! else "he"
    }

    fun setLanguage(language: String) {
        prefs.edit().putString(LANGUAGE_KEY, language).apply()
    }

    fun sizeId(): String {
        val value = prefs.getString(SIZE_KEY, "md")
        return if (SubtitleCatalog.sizes.any { it.id == value }) value!! else "md"
    }

    fun setSize(id: String) {
        prefs.edit().putString(SIZE_KEY, id).apply()
    }

    fun sizeValue(): Float = SubtitleCatalog.sizes.firstOrNull { it.id == sizeId() }?.value ?: 1.15f

    fun titleEnabled(mediaType: String, tmdbId: Int): Boolean {
        return when (prefs.getString(titleKey(mediaType, tmdbId), null)) {
            "on" -> true
            "off" -> false
            else -> prefs.getString(ENABLED_KEY, "on") != "off"
        }
    }

    fun setTitleEnabled(mediaType: String, tmdbId: Int, enabled: Boolean) {
        prefs.edit().putString(titleKey(mediaType, tmdbId), if (enabled) "on" else "off").apply()
    }

    fun episodeEnabled(mediaType: String, tmdbId: Int, season: Int, episode: Int): Boolean {
        return when (prefs.getString(episodeKey(mediaType, tmdbId, season, episode), null)) {
            "on" -> true
            "off" -> false
            else -> titleEnabled(mediaType, tmdbId)
        }
    }

    fun setEpisodeEnabled(mediaType: String, tmdbId: Int, season: Int, episode: Int, enabled: Boolean) {
        prefs.edit().putString(episodeKey(mediaType, tmdbId, season, episode), if (enabled) "on" else "off").apply()
    }

    fun titleOffset(mediaType: String, tmdbId: Int): Double = readOffset(titleOffsetKey(mediaType, tmdbId)) ?: 0.0

    fun setTitleOffset(mediaType: String, tmdbId: Int, offset: Double): Double {
        val next = roundOffset(offset)
        prefs.edit().putString(titleOffsetKey(mediaType, tmdbId), next.toString()).apply()
        return next
    }

    fun seasonOffset(tmdbId: Int, season: Int): Double {
        return readOffset(seasonOffsetKey(tmdbId, season)) ?: titleOffset("tv", tmdbId)
    }

    fun setSeasonOffset(tmdbId: Int, season: Int, offset: Double): Double {
        val next = roundOffset(offset)
        prefs.edit().putString(seasonOffsetKey(tmdbId, season), next.toString()).apply()
        return next
    }

    fun playbackOffset(mediaType: String, tmdbId: Int, season: Int, episode: Int): Double {
        val exact = readOffset(episodeOffsetKey(mediaType, tmdbId, season, episode))
        if (exact != null) return exact
        if (mediaType == "movie") return titleOffset(mediaType, tmdbId)
        return if (season != 0) seasonOffset(tmdbId, season) else titleOffset(mediaType, tmdbId)
    }

    fun setPlaybackOffset(mediaType: String, tmdbId: Int, season: Int, episode: Int, offset: Double): Double {
        val next = roundOffset(offset)
        prefs.edit().putString(episodeOffsetKey(mediaType, tmdbId, season, episode), next.toString()).apply()
        return next
    }

    fun watchPosition(mediaType: String, tmdbId: Int, season: Int, episode: Int): Double {
        return prefs.getString(progressKey(mediaType, tmdbId, season, episode), null)?.toDoubleOrNull() ?: 0.0
    }

    fun saveWatchPosition(mediaType: String, tmdbId: Int, season: Int, episode: Int, position: Double, completed: Boolean) {
        val key = progressKey(mediaType, tmdbId, season, episode)
        prefs.edit().putString(key, if (completed) "0" else position.toString()).apply()
    }

    fun savePlaybackError(details: String) {
        prefs.edit().putString(PLAYBACK_ERROR_KEY, details).apply()
    }

    fun playbackError(): String? = prefs.getString(PLAYBACK_ERROR_KEY, null)

    private fun readOffset(key: String): Double? {
        val raw = prefs.getString(key, null) ?: return null
        return raw.toDoubleOrNull()
    }

    companion object {
        private const val LANGUAGE_KEY = "bitv.subtitleLanguage"
        private const val ENABLED_KEY = "bitv.subtitlesEnabled"
        private const val SIZE_KEY = "bitv.subtitleSize"
        private const val PLAYBACK_ERROR_KEY = "bitv.playbackError"

        fun roundOffset(offset: Double) = round(offset * 10.0) / 10.0

        fun formatOffset(offset: Double): String {
            if (offset == 0.0) return "0.0 שנ׳"
            val sign = if (offset > 0) "+" else ""
            return "$sign${"%.1f".format(offset)} שנ׳"
        }

        fun languageLabel(code: String) = SubtitleCatalog.languages.firstOrNull { it.code == code }?.label ?: code

        private fun titleKey(mediaType: String, tmdbId: Int) = "bitv.subtitlePref.$mediaType.$tmdbId"
        private fun episodeKey(mediaType: String, tmdbId: Int, season: Int, episode: Int) =
            "bitv.subtitlePref.$mediaType.$tmdbId.$season.$episode"
        private fun titleOffsetKey(mediaType: String, tmdbId: Int) = "bitv.subtitleOffset.$mediaType.$tmdbId"
        private fun seasonOffsetKey(tmdbId: Int, season: Int) = "bitv.subtitleOffset.tv.$tmdbId.s$season"
        private fun episodeOffsetKey(mediaType: String, tmdbId: Int, season: Int, episode: Int) =
            "bitv.subtitleOffset.$mediaType.$tmdbId.$season.$episode"
        private fun progressKey(mediaType: String, tmdbId: Int, season: Int, episode: Int) =
            "bitv.progress.$mediaType.$tmdbId.$season.$episode"
    }
}
