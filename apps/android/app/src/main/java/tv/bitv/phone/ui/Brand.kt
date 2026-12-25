package tv.bitv.phone.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import tv.bitv.phone.R

@Composable
fun BrandSplash(onFinished: () -> Unit) {
    val scale = remember { Animatable(0.72f) }
    val alpha = remember { Animatable(0f) }
    val screenAlpha = remember { Animatable(1f) }

    LaunchedEffect(Unit) {
        alpha.animateTo(1f, tween(320))
        scale.animateTo(1f, tween(360, easing = CubicBezierEasing(0.16f, 0.72f, 0.18f, 1f)))
        delay(780)
        scale.animateTo(8.6f, tween(700, easing = CubicBezierEasing(0.16f, 0.72f, 0.18f, 1f)))
        alpha.animateTo(0f, tween(280))
        screenAlpha.animateTo(0f, tween(220))
        onFinished()
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .alpha(screenAlpha.value)
            .background(Color.Black),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier
                .scale(scale.value)
                .alpha(alpha.value),
        ) {
            Image(
                painter = painterResource(R.drawable.logo_b),
                contentDescription = "BiTV",
                modifier = Modifier.height(168.dp),
                contentScale = ContentScale.Fit,
            )
        }
    }
}
