package tv.bitv.phone.data

data class TitleCard(
    val mediaType: String,
    val tmdbId: Int,
    val title: String,
    val overview: String? = null,
    val posterUrl: String? = null,
    val backdropUrl: String? = null,
    val subtitle: String? = null,
    val season: Int = 0,
    val episode: Int = 0,
    val positionSeconds: Double = 0.0,
)

data class HomeRow(
    val id: String,
    val title: String,
    val items: List<TitleCard>,
)

data class HomeData(
    val hero: TitleCard?,
    val rows: List<HomeRow>,
)

data class TvUpdate(
    val available: Boolean,
    val versionCode: Int = 0,
    val versionName: String = "",
    val apkPath: String = "",
)

data class CastMember(
    val id: Int?,
    val name: String,
    val character: String?,
    val profileUrl: String?,
)

data class PersonDetails(
    val id: Int,
    val name: String,
    val biography: String?,
    val profileUrl: String?,
    val credits: List<TitleCard>,
)

data class SeasonSummary(
    val seasonNumber: Int,
    val name: String?,
)

data class TitleDetails(
    val mediaType: String,
    val tmdbId: Int,
    val title: String,
    val overview: String?,
    val posterUrl: String?,
    val backdropUrl: String?,
    val seasons: List<SeasonSummary>,
    val cast: List<CastMember>,
)

data class Episode(
    val episodeNumber: Int,
    val name: String,
    val overview: String?,
    val stillUrl: String?,
)

data class SeasonDetails(
    val show: TitleDetails,
    val name: String,
    val posterUrl: String?,
    val episodes: List<Episode>,
)

data class SourceHit(
    val sourceKey: String,
    val messageId: Int,
    val quality: String?,
    val season: Int?,
    val episode: Int?,
    val playbackPath: String,
    val fileName: String? = null,
    val sourceTitle: String? = null,
    val sizeBytes: Long? = null,
    val caption: String? = null,
    val matched: Boolean = false,
) {
    fun label(): String = fileName ?: caption ?: "${sourceTitle.orEmpty()} · $messageId"
}

data class QualityGroup(
    val quality: String,
    val sources: List<SourceHit>,
)

data class SourceGroup(
    val season: Int?,
    val episode: Int?,
    val qualities: List<QualityGroup>,
)

data class PlaybackPlan(
    val bound: Boolean,
    val parts: List<SourceHit>,
)

data class SourcesPayload(
    val sources: List<SourceHit>,
    val groups: List<SourceGroup>,
    val playback: PlaybackPlan = PlaybackPlan(false, emptyList()),
    val bindingParts: List<SourceHit> = emptyList(),
) {
    fun playParts(): List<SourceHit> {
        if (playback.bound && playback.parts.isNotEmpty()) return playback.parts
        if (playback.parts.isNotEmpty()) return playback.parts
        return sources.take(1)
    }

    fun playable(): List<SourceHit> {
        if (groups.isNotEmpty()) return groups.flatMap { group -> group.qualities.flatMap { it.sources } }
        return sources
    }
}

data class SourceOptionsPayload(
    val options: List<SourceHit>,
    val bindingParts: List<SourceHit>,
)

data class SubtitleOption(
    val id: String,
    val provider: String,
    val subtitleId: String,
    val releaseName: String?,
    val matched: Boolean,
    val automatic: Boolean,
)

data class SubtitleOptionsPayload(
    val items: List<SubtitleOption>,
    val selectedId: String?,
)

data class NextEpisode(
    val season: Int,
    val episode: Int,
    val started: Boolean,
    val seriesCompleted: Boolean = false,
)
