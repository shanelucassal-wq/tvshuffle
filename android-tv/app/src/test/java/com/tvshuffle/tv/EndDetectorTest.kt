package com.tvshuffle.tv

import com.tvshuffle.tv.autopilot.EndDetector
import com.tvshuffle.tv.autopilot.EndDetector.State
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class EndDetectorTest {
    private val min = 60_000L

    @Test fun endsNearTheReportedDuration() {
        val d = EndDetector(43 * min)
        assertFalse(d.observe(0, State.PLAYING, 0, 43 * min, "Pilot"))
        assertFalse(d.observe(20 * min, State.PLAYING, 20 * min, 43 * min, "Pilot"))
        assertTrue(d.observe(43 * min - 20_000, State.PLAYING, 43 * min - 20_000, 43 * min, "Pilot"))
    }

    @Test fun stoppingEarlyIsNotTheEnd() {
        val d = EndDetector(43 * min)
        d.observe(0, State.PLAYING, 0, null, "Pilot")
        assertFalse(d.observe(10 * min, State.STOPPED, null, null, null))
    }

    @Test fun stoppingAfterMostOfTheRuntimeIsTheEnd() {
        val d = EndDetector(43 * min)
        d.observe(0, State.PLAYING, null, null, "Pilot")
        d.observe(30 * min, State.PAUSED, null, null, "Pilot")   // 30 min played
        d.observe(31 * min, State.PLAYING, null, null, "Pilot")   // paused for a minute (not counted)
        assertTrue(d.observe(37 * min, State.NONE, null, null, null)) // 36 min played >= 80%
    }

    @Test fun serviceStartingItsOwnNextEpisodeCountsAsTheEnd() {
        val d = EndDetector(43 * min)
        d.observe(0, State.PLAYING, null, null, "Pilot")
        assertFalse(d.observe(5 * min, State.PLAYING, null, null, "Episode 2"))  // too early: probably a mistake
        assertTrue(d.observe(25 * min, State.PLAYING, null, null, "Episode 2"))
    }

    @Test fun nothingHappensBeforePlaybackStarts() {
        val d = EndDetector(43 * min)
        assertFalse(d.observe(0, State.STOPPED, null, null, null))
        assertFalse(d.observe(60 * min, State.NONE, null, null, null))
    }

    @Test fun youTubeEndsJustBeforeAutoplayEvenForShortVideos() {
        val d = EndDetector.forYouTube(4 * min)
        d.observe(0, State.PLAYING, 0, 4 * min, "Video")
        assertFalse(d.observe(3 * min, State.PLAYING, 3 * min, 4 * min, "Video"))
        assertTrue(d.observe(4 * min - 2_000, State.PLAYING, 4 * min - 2_000, 4 * min, "Video"))
    }
}
