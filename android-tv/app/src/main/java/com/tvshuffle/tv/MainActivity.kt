package com.tvshuffle.tv

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import com.tvshuffle.tv.ui.App
import com.tvshuffle.tv.ui.AppViewModel
import com.tvshuffle.tv.ui.TvShuffleTheme

class MainActivity : ComponentActivity() {
    private val vm: AppViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { TvShuffleTheme { App(vm) } }
    }
}
