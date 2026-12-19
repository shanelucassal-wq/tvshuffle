package com.tvshuffle.tv.autopilot

/**
 * Decides when a show playing in another app has ended, from the "now playing" information that app shares
 * with Android (playback state, position, duration, title). Pure logic so it can be unit tested.
 *
 * Ended when any of these happens after real playback:
 *  1. Position reaches the last [creditsMarginMs] of the reported duration (we move on before the
 *     service's own "next episode" countdown takes over).
 *  2. The app stops/closes its player after at least [minShareOfRuntime] of the expected runtime was played.
 *  3. The title changes (the service started its own next episode) after half the runtime was played.
 */
class EndDetector(
    private val expectedRuntimeMs: Long,
    private val creditsMarginMs: Long = 30_000,
    private val minShareOfRuntime: Double = 0.8,
    private val minDurationMs: Long = 5 * 60_000,
) {
    companion object {
        /** YouTube: no credits to skip, and short videos count. Act just before YouTube's own autoplay. */
        fun forYouTube(expectedRuntimeMs: Long) = EndDetector(expectedRuntimeMs, creditsMarginMs = 2_500, minDurationMs = 0)
    }

    enum class State { PLAYING, PAUSED, BUFFERING, STOPPED, NONE }

    var playedMs: Long = 0
        private set
    var sawPlaying = false
        private set
    private var playingSince: Long? = null
    private var firstTitle: String? = null

    /** Feed every observation. Returns true once the show is considered finished. */
    fun observe(nowMs: Long, state: State, positionMs: Long?, durationMs: Long?, title: String?): Boolean {
        playingSince?.let { playedMs += (nowMs - it).coerceAtLeast(0) }
        playingSince = if (state == State.PLAYING) nowMs else null
        if (state == State.PLAYING) sawPlaying = true
        if (!sawPlaying) return false
        if (title != null && firstTitle == null) firstTitle = title

        if (positionMs != null && durationMs != null && durationMs > minDurationMs &&
            positionMs >= durationMs - creditsMarginMs) return true
        val enough = expectedRuntimeMs > 0 && playedMs >= expectedRuntimeMs * minShareOfRuntime
        if ((state == State.STOPPED || state == State.NONE) && enough) return true
        if (title != null && firstTitle != null && title != firstTitle &&
            expectedRuntimeMs > 0 && playedMs >= expectedRuntimeMs / 2) return true
        return false
    }
}
