package com.tvshuffle.tv

import com.tvshuffle.tv.data.ApiException
import com.tvshuffle.tv.data.PairStartRequest
import com.tvshuffle.tv.data.TvShuffleApi
import com.tvshuffle.tv.data.ServerAddress
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test

class TvShuffleApiTest {
    private lateinit var server: MockWebServer

    @Before fun setUp() { server = MockWebServer().apply { start() } }
    @After fun tearDown() { server.shutdown() }

    private fun url() = server.url("/").toString()

    @Test fun startPairingSendsPlatformAndParsesCode() = runTest {
        server.enqueue(MockResponse().setResponseCode(201).setBody(
            """{"pairing_id":"p1","code":"ABC234","poll_secret":"s","expires_at":"2026-12-18T00:00:00Z","poll_interval_s":3,"extra":1}"""))
        val r = TvShuffleApi(url()).startPairing(PairStartRequest(platform = "android_tv", model = "Test"))
        assertEquals("ABC234", r.code)
        val req = server.takeRequest()
        assertEquals("/v1/devices/pair/start", req.path)
        assertTrue(req.body.readUtf8().contains("\"platform\":\"android_tv\""))
        assertEquals(TvShuffleApi.CLIENT_ID, req.getHeader("X-Client"))
    }

    @Test fun meSendsBearerToken() = runTest {
        server.enqueue(MockResponse().setBody(
            """{"account":{"id":"u","display_name":"Owner"},"device":{"id":"d","platform":"android_tv"},"profiles":[{"id":"p","name":"Main","has_pin":false}]}"""))
        val me = TvShuffleApi(url(), token = "tok").me()
        assertEquals("Main", me.profiles.single().name)
        assertEquals("Bearer tok", server.takeRequest().getHeader("Authorization"))
    }

    @Test fun errorsUseTheServerEnvelope() = runTest {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"error":{"code":"unauthorized","message":"Invalid or revoked device token","details":{}}}"""))
        try {
            TvShuffleApi(url(), token = "bad").me()
            fail("expected ApiException")
        } catch (e: ApiException) {
            assertEquals(401, e.status)
            assertEquals("unauthorized", e.code)
        }
    }

    @Test fun serverAddressIsNormalized() {
        assertEquals("http://192.168.1.5:8000", ServerAddress.normalize("192.168.1.5"))
        assertEquals("http://pc.local:9000", ServerAddress.normalize("http://pc.local:9000/"))
        assertEquals("https://tv.example.com:8000", ServerAddress.normalize("https://tv.example.com"))
    }
}
