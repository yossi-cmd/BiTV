package tv.bitv.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import tv.bitv.app.R

val Bg = Color(0xFF141414)
val Elevated = Color(0xFF181818)
val Accent = Color(0xFFE50914)
val Muted = Color(0xFFB3B3B3)
val Soft = Color(0xFFE5E5E5)
val ErrorText = Color(0xFFF0C9C9)
val SecondaryFill = Color.White.copy(alpha = 0.16f)

val Ploni = FontFamily(
    Font(R.font.ploni_ultralight, FontWeight.ExtraLight),
    Font(R.font.ploni_light, FontWeight.Light),
    Font(R.font.ploni_regular, FontWeight.Normal),
    Font(R.font.ploni_medium, FontWeight.Medium),
    Font(R.font.ploni_demibold, FontWeight.SemiBold),
    Font(R.font.ploni_bold, FontWeight.Bold),
    Font(R.font.ploni_ultrabold, FontWeight.ExtraBold),
    Font(R.font.ploni_black, FontWeight.Black),
)

val Almoni = FontFamily(
    Font(R.font.almoni_regular, FontWeight.Normal),
    Font(R.font.almoni_medium, FontWeight.Medium),
    Font(R.font.almoni_demibold, FontWeight.SemiBold),
    Font(R.font.almoni_bold, FontWeight.Bold),
    Font(R.font.almoni_ultrabold, FontWeight.ExtraBold),
    Font(R.font.almoni_black, FontWeight.Black),
)

private val BaseText = TextStyle(fontFamily = Ploni, color = Color.White, fontSize = 16.sp)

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
fun FocusSurface(
    modifier: Modifier = Modifier,
    focusRequester: FocusRequester? = null,
    onClick: () -> Unit,
    content: @Composable BoxScope.(Boolean) -> Unit,
) {
    var focused by remember { mutableStateOf(false) }
    Box(
        modifier = modifier
            .scale(if (focused) 1.04f else 1f)
            .clip(RoundedCornerShape(4.dp))
            .border(
                width = if (focused) 1.5.dp else 0.dp,
                color = if (focused) Color.White.copy(alpha = 0.7f) else Color.Transparent,
                shape = RoundedCornerShape(4.dp),
            )
            .onFocusChanged { focused = it.isFocused }
            .then(if (focusRequester != null) Modifier.focusRequester(focusRequester) else Modifier)
            .focusable()
            .clickable(onClick = onClick),
    ) {
        content(focused)
    }
}

@Composable
fun PrimaryButton(
    label: String,
    modifier: Modifier = Modifier,
    focusRequester: FocusRequester? = null,
    enabled: Boolean = true,
    onClick: () -> Unit,
) {
    FocusSurface(modifier = modifier, focusRequester = focusRequester, onClick = { if (enabled) onClick() }) { focused ->
        Box(
            Modifier
                .background(if (focused) Color.White.copy(alpha = 0.82f) else Color.White)
                .paddingButton(),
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
    focusRequester: FocusRequester? = null,
    selected: Boolean = false,
    onClick: () -> Unit,
) {
    FocusSurface(modifier = modifier, focusRequester = focusRequester, onClick = onClick) { focused ->
        Box(
            Modifier
                .background(
                    when {
                        selected -> Color.White
                        focused -> Color.White.copy(alpha = 0.28f)
                        else -> SecondaryFill
                    },
                )
                .paddingButton(),
        ) {
            androidx.compose.material3.Text(
                label,
                color = if (selected) Color(0xFF141414) else Color.White,
                fontWeight = FontWeight.SemiBold,
                fontSize = 16.sp,
            )
        }
    }
}

private fun Modifier.paddingButton() = clip(RoundedCornerShape(4.dp)).padding(horizontal = 20.dp, vertical = 10.dp)
