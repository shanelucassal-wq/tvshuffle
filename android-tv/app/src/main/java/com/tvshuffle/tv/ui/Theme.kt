package com.tvshuffle.tv.ui

import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.colorResource
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.darkColorScheme
import com.tvshuffle.tv.R

@Composable
fun TvShuffleTheme(content: @Composable () -> Unit) {
    val scheme = darkColorScheme(
        primary = colorResource(R.color.brand_primary),
        onPrimary = Color.White,
        secondary = colorResource(R.color.brand_accent),
        background = colorResource(R.color.brand_background),
        surface = colorResource(R.color.brand_surface),
        onBackground = colorResource(R.color.brand_text),
        onSurface = colorResource(R.color.brand_text),
    )
    MaterialTheme(colorScheme = scheme, content = content)
}
