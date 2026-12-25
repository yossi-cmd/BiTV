package tv.bitv.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

val Bg = Color(0xFF141414)
val Elevated = Color(0xFF181818)
val Accent = Color(0xFFE50914)
val Muted = Color(0xFFB3B3B3)
val Soft = Color(0xFFE5E5E5)
val ErrorText = Color(0xFFF0C9C9)
val SecondaryFill = Color.White.copy(alpha = 0.16f)
val PagePadding = 16.dp

private val BaseText = TextStyle(color = Color.White, fontSize = 16.sp)

private val BiTvTypography = Typography(
    displayLarge = BaseText,
    displayMedium = BaseText,
    displaySmall = BaseText,
    headlineLarge = BaseText,
    headlineMedium = BaseText,
    headlineSmall = BaseText,
    titleLarge = BaseText,
    titleMedium = BaseText,
    titleSmall = BaseText,
    bodyLarge = BaseText,
    bodyMedium = BaseText,
    bodySmall = BaseText,
    labelLarge = BaseText,
    labelMedium = BaseText,
    labelSmall = BaseText,
)

@Composable
fun BiTvTheme(content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Rtl) {
        MaterialTheme(
            colorScheme = darkColorScheme(
                background = Bg,
                surface = Elevated,
                primary = Color.White,
                onBackground = Color.White,
                onSurface = Color.White,
            ),
            typography = BiTvTypography,
            content = content,
        )
    }
}

@Composable
fun TouchSurface(
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
    content: @Composable BoxScope.() -> Unit,
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(6.dp))
            .clickable(onClick = onClick),
        content = content,
    )
}

@Composable
fun PrimaryButton(
    label: String,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    TouchSurface(modifier = modifier, onClick = { if (enabled) onClick() }) {
        Box(
            Modifier
                .background(Color.White)
                .padding(horizontal = 18.dp, vertical = 10.dp),
        ) {
            androidx.compose.material3.Text(
                label,
                color = Color(0xFF141414).copy(alpha = if (enabled) 1f else 0.45f),
                fontWeight = FontWeight.SemiBold,
                fontSize = 16.sp,
            )
        }
    }
}

@Composable
fun SecondaryButton(
    label: String,
    modifier: Modifier = Modifier,
    selected: Boolean = false,
    onClick: () -> Unit,
) {
    TouchSurface(modifier = modifier, onClick = onClick) {
        Box(
            Modifier
                .background(if (selected) Color.White else SecondaryFill)
                .padding(horizontal = 14.dp, vertical = 8.dp),
        ) {
            androidx.compose.material3.Text(
                label,
                color = if (selected) Color(0xFF141414) else Color.White,
                fontWeight = FontWeight.SemiBold,
                fontSize = 14.sp,
            )
        }
    }
}
