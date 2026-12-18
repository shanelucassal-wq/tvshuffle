package com.tvshuffle.tv

import com.tvshuffle.tv.data.Home
import com.tvshuffle.tv.data.TvShuffleApi
import com.tvshuffle.tv.data.Slot
import com.tvshuffle.tv.ui.format24
import com.tvshuffle.tv.ui.playerHtml
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class FormatTest {
    @Test fun twelveHourTimes() {
        assertEquals("8:00 PM", format24("20:00"))
        assertEquals("12:30 AM", format24("00:30"))
        assertEquals("12:00 PM", format24("12:00"))
    }

    @Test fun homeParsesWithNullsAndExtraFields() {
        val h = TvShuffleApi.json.decodeFromString(Home.serializer(),
            """{"now":null,"up_next":[],"continue_watching":[],"new_youtube":[],"channels":[{"id":"c","name":"Eve","next_start":null}],"pending_confirmation":null,"timezone":"America/New_York"}""")
        assertNull(h.now)
        assertEquals("Eve", h.channels.single().name)
    }

    @Test fun youTubeSlotParsesWithNullSeason() {
        val s = TvShuffleApi.json.decodeFromString(Slot.serializer(),
            """{"id":"s","channel_id":"c","channel":"Eve","schedule_id":"x","starts_at":"2026-12-18T22:00:00Z","ends_at_estimated":"2026-12-18T22:20:00Z","item":{"type":"youtube_video","id":"v","show_id":"yc","show":"Science","season":null,"episode":null,"title":"Sci new","runtime_minutes":20,"provider":"youtube","provider_name":"YouTube","youtube_video_id":"abc_DEF-123","thumbnail_url":null},"state":"planned","generation":1}""")
        assertTrue(s.item.isYouTube)
        assertEquals("abc_DEF-123", s.item.youtubeVideoId)
        assertEquals("Science (YouTube)", s.item.label())
    }

    @Test fun playerPageOnlyAcceptsSafeVideoIds() {
        val html = playerHtml("abc'};alert(1);//")
        assertFalse(html.contains("alert(1)"))
        assertTrue(html.contains("https://www.youtube.com/iframe_api"))
        assertTrue(playerHtml("abc_DEF-123").contains("videoId:'abc_DEF-123'"))
    }
}
