package tv.bitv.app.ui

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.BringIntoViewSpec
import androidx.compose.foundation.gestures.LocalBringIntoViewSpec
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import tv.bitv.app.data.SourceHit
import tv.bitv.app.data.TitleCard

val PagePadding = 40.dp

/** Keeps a focused item at the same screen position instead of scrolling it to the edge. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun PivotScrolling(pivot: Float = 0.32f, content: @Composable () -> Unit) {
    val spec = remember(pivot) {
        object : BringIntoViewSpec {
            override fun calculateScrollDistance(offset: Float, size: Float, containerSize: Float): Float {
                // Already fully on screen: keep the current framing, the way a hovered web row stays put.
                if (offset >= 0f && offset + size <= containerSize) return 0f
                val target = containerSize * pivot
                return offset - target
            }
        }
    }
    CompositionLocalProvider(LocalBringIntoViewSpec provides spec, content = content)
}

@Composable
fun shimmerBrush(): Brush {
    val transition = rememberInfiniteTransition(label = "shimmer")
    val x by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1600f,
        animationSpec = infiniteRepeatable(tween(1400, easing = LinearEasing), RepeatMode.Restart),
        label = "shimmerX",
    )
    return Brush.linearGradient(
        colors = listOf(Color(0xFF1F1F1F), Color(0xFF2A2A2A), Color(0xFF1F1F1F)),
        start = Offset(x - 600f, 0f),
        end = Offset(x, 0f),
    )
}

@Composable
fun SkeletonBox(modifier: Modifier, radius: Dp = 3.dp) {
    Box(modifier.clip(RoundedCornerShape(radius)).background(shimmerBrush()))
}

@Composable
fun HomeSkeleton() {
    Column(Modifier.fillMaxSize()) {
        SkeletonBox(Modifier.fillMaxWidth().height(420.dp), radius = 0.dp)
        repeat(3) {
            Column(Modifier.padding(horizontal = PagePadding, vertical = 12.dp)) {
                SkeletonBox(Modifier.width(160.dp).height(22.dp))
                Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    repeat(7) { SkeletonBox(Modifier.width(132.dp).height(198.dp)) }
                }
            }
        }
    }
}

@Composable
fun TitleSkeleton() {
    SkeletonBox(Modifier.fillMaxSize(), radius = 0.dp)
}

@Composable
fun GridSkeleton(columns: Int = 6) {
    Column(Modifier.padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        repeat(2) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                repeat(columns) {
                    SkeletonBox(Modifier.weight(1f).aspectRatio(2f / 3f))
                }
            }
        }
    }
}

@Composable
fun PosterCard(
    item: TitleCard,
    modifier: Modifier = Modifier,
    showLabelAlways: Boolean = false,
    onOpen: (TitleCard) -> Unit,
) {
    FocusSurface(modifier = modifier, onClick = { onOpen(item) }) { focused ->
        Box(
            Modifier
                .fillMaxWidth()
                .aspectRatio(2f / 3f)
                .clip(RoundedCornerShape(3.dp))
                .background(Color(0xFF222222)),
        ) {
            if (item.posterUrl != null) {
                AsyncImage(
                    model = item.posterUrl,
                    contentDescription = item.title,
                    modifier = Modifier.fillMaxSize(),
                    contentScale = ContentScale.Crop,
                )
            } else {
                Text(
                    item.title,
                    color = Muted,
                    fontSize = 13.sp,
                    modifier = Modifier.align(Alignment.Center).padding(10.dp),
                )
            }
            if (focused || showLabelAlways || item.subtitle != null) {
                Column(
                    Modifier
                        .align(Alignment.BottomStart)
                        .fillMaxWidth()
                        .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.9f))))
                        .padding(8.dp),
                ) {
                    Text(item.title, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    item.subtitle?.let { Text(it, color = Color(0xFFD0D0D0), fontSize = 11.sp, modifier = Modifier.padding(top = 2.dp)) }
                }
            }
        }
    }
}

@Composable
fun MediaRow(title: String, items: List<TitleCard>, onOpen: (TitleCard) -> Unit) {
    if (items.isEmpty()) return
    Column(Modifier.padding(top = 22.dp)) {
        Text(
            title,
            color = Color.White,
            fontSize = 19.sp,
            fontWeight = FontWeight.SemiBold,
            fontFamily = Almoni,
            modifier = Modifier.padding(horizontal = PagePadding),
        )
        LazyRow(
            contentPadding = PaddingValues(horizontal = PagePadding, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(items, key = { "${it.mediaType}-${it.tmdbId}" }) { item ->
                PosterCard(item, Modifier.width(132.dp), showLabelAlways = item.subtitle != null, onOpen = onOpen)
            }
        }
    }
}

@Composable
fun HeroGradients() {
    // RTL: the text sits on the right, so the dark fade runs from the right edge.
    Box(Modifier.fillMaxSize().background(Brush.horizontalGradient(listOf(Color.Transparent, Bg.copy(alpha = 0.55f), Bg))))
    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.3f), Color.Transparent, Bg))))
}

fun qualityLabel(quality: String?): String {
    return when (quality?.lowercase()) {
        "sd" -> "רגיל"
        null, "unknown", "" -> "נגן"
        else -> quality.uppercase()
    }
}

/** Picks one source per quality, preferring the largest file, like the web SourceList. */
fun bestPerQuality(sources: List<SourceHit>): List<SourceHit> {
    val map = LinkedHashMap<String, SourceHit>()
    for (source in sources) {
        val key = (source.quality ?: "unknown").lowercase()
        val current = map[key]
        if (current == null || (source.sizeBytes ?: 0) > (current.sizeBytes ?: 0)) map[key] = source
    }
    return map.values.toList()
}

fun formatBytes(size: Long?): String {
    if (size == null || size <= 0) return "גודל לא ידוע"
    val units = listOf("B", "KB", "MB", "GB")
    var value = size.toDouble()
    var unit = 0
    while (value >= 1024 && unit < units.size - 1) {
        value /= 1024
        unit += 1
    }
    return if (unit == 0) "${value.toInt()} ${units[unit]}" else "%.1f %s".format(value, units[unit])
}

fun formatTime(seconds: Double): String {
    if (!seconds.isFinite() || seconds < 0) return "0:00"
    val total = seconds.toLong()
    val hours = total / 3600
    val minutes = (total % 3600) / 60
    val secs = total % 60
    return if (hours > 0) "%d:%02d:%02d".format(hours, minutes, secs) else "%d:%02d".format(minutes, secs)
}

@Composable
fun RowScope.Grow() = androidx.compose.foundation.layout.Spacer(Modifier.weight(1f))
