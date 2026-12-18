package com.tvshuffle.tv

import android.content.Intent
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
        handleAutopilot(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleAutopilot(intent)
    }

    private fun handleAutopilot(intent: Intent?) {
        val ch = intent?.getStringExtra(com.tvshuffle.tv.autopilot.Autopilot.EXTRA_CONTINUE_CHANNEL) ?: return
        val sess = intent.getStringExtra(com.tvshuffle.tv.autopilot.Autopilot.EXTRA_FINISHED_SESSION)
        intent.removeExtra(com.tvshuffle.tv.autopilot.Autopilot.EXTRA_CONTINUE_CHANNEL)
        vm.autoContinue(ch, sess)
    }

    override fun onResume() {
        super.onResume()
        // Coming back from a streaming app: refresh so "Did you finish?" appears.
        vm.onResume()
    }
}
