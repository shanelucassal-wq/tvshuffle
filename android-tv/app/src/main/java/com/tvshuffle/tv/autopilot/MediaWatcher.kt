package com.tvshuffle.tv.autopilot

import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.service.notification.NotificationListenerService

/**
 * TVShuffle Auto only (declared in the auto manifest). Android gives apps with notification access the list of
 * active media sessions: the "now playing" state that streaming apps publish for the TV's remote and home screen.
 * We follow the session of the app TVShuffle handed off to and tell [Autopilot] when the show ends.
 * Nothing is read from inside the other app, and no video is touched.
 */
class MediaWatcher : NotificationListenerService() {
    private val main = Handler(Looper.getMainLooper())
    private var manager: MediaSessionManager? = null
    private var controller: MediaController? = null
    private var detector: EndDetector? = null
    private var handoffSession: String? = null

    private val sessionsChanged = MediaSessionManager.OnActiveSessionsChangedListener { rescan() }

    private val callback = object : MediaController.Callback() {
        override fun onPlaybackStateChanged(state: PlaybackState?) = check()
        override fun onMetadataChanged(metadata: MediaMetadata?) = check()
        override fun onSessionDestroyed() { check(destroyed = true); rescan() }
    }

    /** YouTube videos are short and autoplay quickly, so look every second instead of every ten. */
    private var fastTick = false
    private val tick = object : Runnable {
        override fun run() { check(); main.postDelayed(this, if (fastTick) 1_000 else 10_000) }
    }

    override fun onListenerConnected() {
        instance = this
        manager = getSystemService(MediaSessionManager::class.java)
        runCatching { manager?.addOnActiveSessionsChangedListener(sessionsChanged, Autopilot.watcherComponent(this), main) }
        rescan()
        main.post(tick)
    }

    override fun onListenerDisconnected() {
        main.removeCallbacks(tick)
        runCatching { manager?.removeOnActiveSessionsChangedListener(sessionsChanged) }
        controller?.unregisterCallback(callback)
        controller = null
        instance = null
    }

    fun rescan() {
        val h = Autopilot.current(this)
        if (h == null) { controller?.unregisterCallback(callback); controller = null; detector = null; handoffSession = null; return }
        if (h.sessionId != handoffSession) {
            handoffSession = h.sessionId
            fastTick = h.packageName.contains("youtube")
            detector = if (fastTick) EndDetector.forYouTube(h.runtimeMinutes * 60_000L)
                else EndDetector(h.runtimeMinutes * 60_000L)
        }
        val sessions = runCatching { manager?.getActiveSessions(Autopilot.watcherComponent(this)) }.getOrNull().orEmpty()
        val match = sessions.firstOrNull { it.packageName == h.packageName }
        if (match?.sessionToken != controller?.sessionToken) {
            controller?.unregisterCallback(callback)
            controller = match
            match?.registerCallback(callback, main)
        }
        Autopilot.lastStatus = if (match == null) "Waiting for ${h.title} to start playing" else "Following ${h.title}"
        check()
    }

    private fun check(destroyed: Boolean = false) {
        val h = Autopilot.current(this) ?: return
        val d = detector ?: return
        val c = controller
        val ps = if (destroyed) null else c?.playbackState
        val state = when (ps?.state) {
            PlaybackState.STATE_PLAYING, PlaybackState.STATE_FAST_FORWARDING, PlaybackState.STATE_REWINDING -> EndDetector.State.PLAYING
            PlaybackState.STATE_PAUSED -> EndDetector.State.PAUSED
            PlaybackState.STATE_BUFFERING, PlaybackState.STATE_CONNECTING -> EndDetector.State.BUFFERING
            PlaybackState.STATE_STOPPED, PlaybackState.STATE_ERROR -> EndDetector.State.STOPPED
            else -> EndDetector.State.NONE
        }
        // Position as of now: the reported position plus time elapsed since it was reported, at the playback speed.
        val pos = ps?.let {
            if (it.position < 0) null
            else if (it.state == PlaybackState.STATE_PLAYING) it.position + ((SystemClock.elapsedRealtime() - it.lastPositionUpdateTime) * it.playbackSpeed).toLong()
            else it.position
        }
        val md = if (destroyed) null else c?.metadata
        val duration = md?.getLong(MediaMetadata.METADATA_KEY_DURATION)?.takeIf { it > 0 }
        val title = md?.getString(MediaMetadata.METADATA_KEY_TITLE)
        if (d.observe(System.currentTimeMillis(), state, pos, duration, title)) {
            controller?.unregisterCallback(callback)
            controller = null
            detector = null
            handoffSession = null
            Autopilot.finished(this, h)
        }
    }

    companion object {
        @Volatile var instance: MediaWatcher? = null
    }
}
