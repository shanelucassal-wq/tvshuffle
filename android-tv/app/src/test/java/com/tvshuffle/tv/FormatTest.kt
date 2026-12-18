package com.tvshuffle.tv

import com.tvshuffle.tv.data.Home
import com.tvshuffle.tv.data.TvShuffleApi
import com.tvshuffle.tv.ui.format24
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
}
