package tv.bitv.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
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
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import tv.bitv.phone.data.SourceHit
import tv.bitv.phone.data.TitleCard

@Composable
fun PosterCard(
    item: TitleCard,
    modifier: Modifier = Modifier,
    onOpen: (TitleCard) -> Unit,
) {
    TouchSurface(modifier = modifier, onClick = { onOpen(item) }) {
        Box(
            Modifier
                .fillMaxWidth()
                .aspectRatio(2f / 3f)
                .clip(RoundedCornerShape(6.dp))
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
            if (item.subtitle != null) {
                Column(
                    Modifier
                        .align(Alignment.BottomStart)
                        .fillMaxWidth()
                        .background(Brush.verticalGradient(listOf(Color.Transparent, Color.Black.copy(alpha = 0.9f))))
                        .padding(8.dp),
                ) {
                    Text(item.title, color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    Text(item.subtitle, color = Color(0xFFD0D0D0), fontSize = 11.sp, modifier = Modifier.padding(top = 2.dp))
                }
            }
        }
    }
}

@Composable
fun MediaRow(title: String, items: List<TitleCard>, onOpen: (TitleCard) -> Unit) {
    if (items.isEmpty()) return
    Column(Modifier.padding(top = 18.dp)) {
        Text(
            title,
            color = Color.White,
            fontSize = 18.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(horizontal = PagePadding),
        )
        LazyRow(
            contentPadding = PaddingValues(horizontal = PagePadding, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(items, key = { "${it.mediaType}-${it.tmdbId}" }) { item ->
                PosterCard(item, Modifier.width(118.dp), onOpen = onOpen)
            }
        }
    }
}

@Composable
fun HeroGradients() {
    Box(Modifier.fillMaxSize().background(Brush.verticalGradient(listOf(Color.Black.copy(alpha = 0.25f), Color.Transparent, Bg))))
}

fun qualityLabel(quality: String?): String {
    return when (quality?.lowercase()) {
        "sd" -> "רגיל"
        null, "unknown", "" -> "נגן"
        else -> quality.uppercase()
    }
}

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
fun LoadingWheel(modifier: Modifier = Modifier, color: Color = Color.White) {
    CircularProgressIndicator(
        modifier = modifier.size(36.dp),
        color = color,
        strokeWidth = 3.dp,
    )
}

@Composable
fun LoadingPlayButton(modifier: Modifier = Modifier) {
    Box(
        modifier
            .clip(RoundedCornerShape(6.dp))
            .background(Color.White.copy(alpha = 0.28f))
            .padding(horizontal = 18.dp, vertical = 10.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text("נגן", color = Color.Transparent, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
        CircularProgressIndicator(
            modifier = Modifier.size(18.dp),
            color = Color.White.copy(alpha = 0.85f),
            strokeWidth = 2.dp,
        )
    }
}

@Composable
fun BrandWordmark(modifier: Modifier = Modifier) {
    androidx.compose.foundation.Image(
        painter = androidx.compose.ui.res.painterResource(tv.bitv.phone.R.drawable.logo_wordmark),
        contentDescription = "BiTV",
        modifier = modifier.height(28.dp),
        contentScale = ContentScale.Fit,
    )
}
