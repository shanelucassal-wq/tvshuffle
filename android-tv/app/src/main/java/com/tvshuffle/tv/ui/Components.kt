package com.tvshuffle.tv.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.tv.material3.Button
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.OutlinedButton
import androidx.tv.material3.Text
import coil.compose.AsyncImage
import com.tvshuffle.tv.R

/** Standard button widths, so rows of buttons line up. */
object ButtonWidth {
    val Small: Dp = 130.dp
    val Medium: Dp = 180.dp
    val Large: Dp = 240.dp
    val Square: Dp = 64.dp
}

/** Every button in the main screens goes through here: fixed width, one line, centred text. */
@Composable
fun TvButton(text: String, onClick: () -> Unit, modifier: Modifier = Modifier, primary: Boolean = false, width: Dp = ButtonWidth.Medium) {
    val content: @Composable () -> Unit = {
        Text(text, maxLines = 1, overflow = TextOverflow.Ellipsis, textAlign = TextAlign.Center, modifier = Modifier.width(width - 32.dp))
    }
    if (primary) Button(onClick = onClick, modifier = modifier.width(width)) { content() }
    else OutlinedButton(onClick = onClick, modifier = modifier.width(width)) { content() }
}

/** A picture from the web (TVmaze, YouTube), with a dark film-grain placeholder while it loads or when there is none. */
@Composable
fun Art(url: String?, modifier: Modifier = Modifier, corner: Dp = 10.dp, scale: ContentScale = ContentScale.Crop) {
    val shape = RoundedCornerShape(corner)
    Box(
        modifier.clip(shape).background(
            Brush.linearGradient(listOf(MaterialTheme.colorScheme.surface, Color(0xFF2A1218)))
        ),
        contentAlignment = Alignment.Center,
    ) {
        if (url == null) {
            Image(painterResource(R.drawable.app_icon), contentDescription = null, modifier = Modifier.height(48.dp), alpha = 0.35f)
        } else {
            AsyncImage(model = url, contentDescription = null, contentScale = scale, modifier = Modifier.fillMaxSize())
        }
    }
}

/** Dark fade over a picture so white text on it stays readable. */
fun scrimLeft(bg: Color): Brush = Brush.horizontalGradient(0f to bg, 0.45f to bg.copy(alpha = 0.85f), 1f to Color.Transparent)
fun scrimBottom(bg: Color): Brush = Brush.verticalGradient(0.3f to Color.Transparent, 1f to bg)
