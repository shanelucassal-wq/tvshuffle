package com.tvshuffle.tv.ui

import android.annotation.SuppressLint
import android.os.Handler
import android.os.Looper
import android.view.View
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebView
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.viewinterop.AndroidView
import com.tvshuffle.tv.BuildConfig

/**
 * Full-screen YouTube playback with the official IFrame Player API (no downloading, no stream extraction,
 * ads and YouTube's own controls untouched). The page is loaded with an https base URL named after the app id
 * so YouTube receives the Referer it requires from embedded players in apps.
 *
 * Remote: OK / Play-Pause toggles, Right skips ahead 30 s, Left goes back 10 s, Up = next video, Back = leave.
 */
@SuppressLint("SetJavaScriptEnabled")
@Composable
fun YouTubePlayerScreen(videoId: String, onEnded: () -> Unit, onError: (Int) -> Unit, onNext: () -> Unit, onExit: () -> Unit) {
    val focus = remember { FocusRequester() }
    val holder = remember { arrayOfNulls<WebView>(1) }
    val main = remember { Handler(Looper.getMainLooper()) }
    fun js(code: String) { holder[0]?.evaluateJavascript(code, null) }

    BackHandler { onExit() }
    Box(
        Modifier.fillMaxSize().background(Color.Black).focusRequester(focus).focusable()
            .onKeyEvent { e ->
                if (e.type != KeyEventType.KeyDown) return@onKeyEvent false
                when (e.key) {
                    Key.DirectionCenter, Key.Enter, Key.MediaPlayPause, Key.Spacebar -> { js("tvsToggle()"); true }
                    Key.MediaPlay -> { js("player.playVideo()"); true }
                    Key.MediaPause -> { js("player.pauseVideo()"); true }
                    Key.DirectionRight, Key.MediaFastForward -> { js("tvsSeek(30)"); true }
                    Key.DirectionLeft, Key.MediaRewind -> { js("tvsSeek(-10)"); true }
                    Key.DirectionUp, Key.MediaNext -> { onNext(); true }
                    else -> false
                }
            }
    ) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = { ctx ->
                WebView(ctx).apply {
                    isFocusable = false
                    isFocusableInTouchMode = false
                    importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
                    setBackgroundColor(android.graphics.Color.BLACK)
                    settings.javaScriptEnabled = true
                    settings.mediaPlaybackRequiresUserGesture = false
                    settings.domStorageEnabled = true
                    webChromeClient = WebChromeClient()
                    addJavascriptInterface(object {
                        @JavascriptInterface fun ended() { main.post(onEnded) }
                        @JavascriptInterface fun error(code: Int) { main.post { onError(code) } }
                    }, "TVS")
                    holder[0] = this
                }
            },
            update = { web ->
                if (web.tag != videoId) {
                    web.tag = videoId
                    web.loadDataWithBaseURL(ORIGIN, playerHtml(videoId), "text/html", "utf-8", null)
                }
            },
        )
    }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    DisposableEffect(Unit) {
        onDispose { holder[0]?.apply { loadUrl("about:blank"); destroy() }; holder[0] = null }
    }
}

/** YouTube expects embedded players in apps to identify themselves with an https URL built from the app id. */
private val ORIGIN = "https://${BuildConfig.APPLICATION_ID}"

internal fun playerHtml(videoId: String): String {
    val safeId = videoId.filter { it.isLetterOrDigit() || it == '-' || it == '_' }
    return """
<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>html,body{margin:0;height:100%;background:#000;overflow:hidden}#p{width:100vw;height:100vh}</style></head>
<body><div id="p"></div>
<script src="https://www.youtube.com/iframe_api"></script>
<script>
var player;
function onYouTubeIframeAPIReady(){
  player = new YT.Player('p', {width:'100%', height:'100%', videoId:'$safeId',
    playerVars:{autoplay:1, playsinline:1, rel:0, origin:'$ORIGIN'},
    events:{
      onReady:function(e){ e.target.playVideo(); },
      onStateChange:function(e){ if(e.data===YT.PlayerState.ENDED){ TVS.ended(); } },
      onError:function(e){ TVS.error(e.data); }
    }});
}
function tvsToggle(){ if(!player||!player.getPlayerState) return; if(player.getPlayerState()===1){player.pauseVideo();}else{player.playVideo();} }
function tvsSeek(d){ if(!player||!player.getCurrentTime) return; player.seekTo(Math.max(0, player.getCurrentTime()+d), true); }
</script></body></html>
""".trimIndent()
}
