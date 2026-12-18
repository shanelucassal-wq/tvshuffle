package com.tvshuffle.tv.ui

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.KeyEvent
import android.view.View
import android.view.WindowManager
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.widget.FrameLayout
import com.tvshuffle.tv.BuildConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

/** Connects the full-screen player activity to MainController, which decides what plays next. */
object PlayerBridge {
    interface Listener {
        fun onEnded()
        fun onError(code: Int)
        fun onNext()
        fun onExit()
    }

    /** The YouTube video id to show, or null to close the player. */
    val videoId = MutableStateFlow<String?>(null)
    @Volatile var listener: Listener? = null
    @Volatile var open = false

    fun show(context: Context) {
        if (open) return
        open = true
        context.startActivity(Intent(context, YouTubePlayerActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}

/**
 * Full-screen YouTube playback with the official IFrame Player API (no downloading, no stream extraction,
 * ads and YouTube's own controls untouched). A plain activity with nothing drawn over or behind the WebView,
 * because many TVs show video on a separate layer under the app window that any app background would hide.
 * The page uses an https base URL named after the app id so YouTube receives the Referer it requires.
 *
 * Remote: OK / Play-Pause toggles, Right skips ahead 30 s, Left goes back 10 s, Up = next video, Back = leave.
 */
class YouTubePlayerActivity : Activity() {
    private lateinit var web: WebView
    private val main = Handler(Looper.getMainLooper())
    private val scope = CoroutineScope(Dispatchers.Main)
    private var watch: Job? = null
    private var loaded: String? = null

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or WindowManager.LayoutParams.FLAG_FULLSCREEN)
        web = WebView(this).apply {
            setBackgroundColor(Color.TRANSPARENT)
            isFocusable = false
            importantForAccessibility = View.IMPORTANT_FOR_ACCESSIBILITY_NO
            settings.javaScriptEnabled = true
            settings.mediaPlaybackRequiresUserGesture = false
            settings.domStorageEnabled = true
            webChromeClient = WebChromeClient()
            addJavascriptInterface(object {
                @JavascriptInterface fun ended() { main.post { PlayerBridge.listener?.onEnded() } }
                @JavascriptInterface fun error(code: Int) { main.post { PlayerBridge.listener?.onError(code) } }
            }, "TVS")
        }
        setContentView(FrameLayout(this).apply {
            addView(web, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        })
        watch = scope.launch {
            PlayerBridge.videoId.collect { id ->
                if (id == null) finish()
                else if (id != loaded) {
                    loaded = id
                    web.loadDataWithBaseURL(ORIGIN, playerHtml(id), "text/html", "utf-8", null)
                }
            }
        }
    }

    private fun js(code: String) = web.evaluateJavascript(code, null)

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        if (event.action != KeyEvent.ACTION_DOWN) return super.dispatchKeyEvent(event)
        when (event.keyCode) {
            KeyEvent.KEYCODE_DPAD_CENTER, KeyEvent.KEYCODE_ENTER, KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_SPACE -> js("tvsToggle()")
            KeyEvent.KEYCODE_MEDIA_PLAY -> js("player.playVideo()")
            KeyEvent.KEYCODE_MEDIA_PAUSE -> js("player.pauseVideo()")
            KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_MEDIA_FAST_FORWARD -> js("tvsSeek(30)")
            KeyEvent.KEYCODE_DPAD_LEFT, KeyEvent.KEYCODE_MEDIA_REWIND -> js("tvsSeek(-10)")
            KeyEvent.KEYCODE_DPAD_UP, KeyEvent.KEYCODE_MEDIA_NEXT -> PlayerBridge.listener?.onNext()
            KeyEvent.KEYCODE_BACK -> { PlayerBridge.listener?.onExit(); finish() }
            else -> return super.dispatchKeyEvent(event)
        }
        return true
    }

    override fun onDestroy() {
        watch?.cancel()
        PlayerBridge.open = false
        web.loadUrl("about:blank")
        web.destroy()
        super.onDestroy()
    }
}

/** YouTube expects embedded players in apps to identify themselves with an https URL built from the app id. */
private val ORIGIN = "https://${BuildConfig.APPLICATION_ID}"

internal fun playerHtml(videoId: String): String {
    val safeId = videoId.filter { it.isLetterOrDigit() || it == '-' || it == '_' }
    return """
<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1">
<style>html,body{margin:0;width:100%;height:100%;background:#000;overflow:hidden}#p{position:fixed;inset:0;width:100%;height:100%}</style></head>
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
