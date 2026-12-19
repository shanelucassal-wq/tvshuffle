package com.tvshuffle.tv.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.decodeFromString
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

class ApiException(val status: Int, val code: String, message: String) : Exception(message)

/** Thin client for the TVShuffle backend. All programming logic stays on the server. */
class TvShuffleApi(
    baseUrl: String,
    private val token: String? = null,
    private val profileId: String? = null,
    private val client: OkHttpClient = defaultClient,
) {
    private val base = baseUrl.trimEnd('/') + "/v1"

    suspend fun branding(): Branding = get("/branding")
    suspend fun startPairing(body: PairStartRequest): PairStartResponse = post("/devices/pair/start", body)
    suspend fun pollPairing(pairingId: String, pollSecret: String): PairPollResponse =
        get("/devices/pair/$pairingId", mapOf("X-Poll-Secret" to pollSecret))
    suspend fun me(): Me = get("/me")
    suspend fun unlock(profileId: String, pin: String): Unit {
        post<PinRequest, kotlinx.serialization.json.JsonObject>("/profiles/$profileId/unlock", PinRequest(pin))
    }

    // ---------- Phase 2 ----------
    suspend fun home(): Home = get("/home")
    suspend fun guide(fromIso: String, toIso: String): Guide =
        get("/guide?from=${enc(fromIso)}&to=${enc(toIso)}")
    suspend fun search(q: String): CatalogSearch = get("/catalog/search?q=${enc(q)}")
    suspend fun library(): List<LibraryEntry> = get("/library")
    suspend fun addShow(externalId: Int, provider: String?): LibraryEntry =
        post("/library", LibraryAdd(ShowRef(id = externalId), provider))
    suspend fun setProvider(entryId: String, provider: String): LibraryEntry =
        send("PATCH", "/library/$entryId", LibraryUpdate(provider))
    suspend fun removeShow(entryId: String) { sendNoContent("DELETE", "/library/$entryId") }
    suspend fun providers(platform: String): List<ProviderInfo> = get("/providers?platform=$platform")
    suspend fun channels(): List<Channel> = get("/channels")
    suspend fun createChannel(name: String, startTime: String, kind: String = "nightly"): Channel =
        post("/channels", ChannelIn(name = name, schedule = ScheduleIn(kind = kind, startTimeLocal = startTime)))
    suspend fun deleteChannel(id: String) { sendNoContent("DELETE", "/channels/$id") }
    suspend fun addToChannel(channelId: String, sourceId: String, sourceType: String = "show", chronologyMode: String = "broadcast"): Channel =
        post("/channels/$channelId/items", ChannelItemIn(sourceId, sourceType, chronologyMode))
    suspend fun franchises(): List<Franchise> = get("/franchises")
    suspend fun removeFromChannel(channelId: String, itemId: String): Channel =
        send<Unit?, Channel>("DELETE", "/channels/$channelId/items/$itemId", null)
    suspend fun reorderChannel(channelId: String, itemIds: List<String>): Channel =
        send("PUT", "/channels/$channelId/items/order", ReorderRequest(itemIds))
    suspend fun setStartTime(scheduleId: String, time: String): ScheduleOut =
        send("PATCH", "/schedules/$scheduleId", ScheduleUpdate(startTimeLocal = time, kind = "nightly"))
    suspend fun setAnytime(scheduleId: String): ScheduleOut =
        send("PATCH", "/schedules/$scheduleId", ScheduleUpdate(kind = "anytime"))
    suspend fun skipSlot(slotId: String): Guide = post("/slots/$slotId/skip", emptyMap<String, String>())
    suspend fun resolve(itemId: String, platform: String): PlaybackResolve =
        get("/playback/resolve?item_id=$itemId&platform=$platform")
    suspend fun startBinge(sourceType: String, sourceId: String): BingeOut = post("/binge", BingeIn(sourceType, sourceId))
    suspend fun stopBinge() { sendNoContent("DELETE", "/binge") }
    suspend fun nextSlot(channelId: String): Slot? = get("/playback/next?channel_id=$channelId")
    suspend fun startSession(body: SessionStart): SessionOut = post("/playback/sessions", body)
    suspend fun outcome(sessionId: String, outcome: String, reportedBy: String = "user") {
        sendNoContent("POST", "/playback/sessions/$sessionId/outcome", SessionOutcome(outcome, reportedBy))
    }

    // ---------- Phase 3: YouTube ----------
    suspend fun youtubeStatus(): YouTubeStatus = get("/youtube/status")
    suspend fun youtubeSignIn(): YouTubeSignIn = post("/youtube/sign-in", emptyMap<String, String>())
    suspend fun youtubeSignInPoll(): YouTubeSignInPoll = post("/youtube/sign-in/poll", emptyMap<String, String>())
    suspend fun youtubeDisconnect() { sendNoContent("POST", "/youtube/disconnect", emptyMap<String, String>()) }
    suspend fun youtubeSubscriptions(): List<YouTubeChannel> = get("/youtube/subscriptions")
    suspend fun youtubeFollows(): List<YouTubeFollow> = get("/youtube/follows")
    suspend fun youtubeFollow(youtubeId: String): YouTubeFollow = post("/youtube/follows", YouTubeFollowIn(youtubeId = youtubeId))
    suspend fun youtubeUpdateFollow(id: String, body: YouTubeFollowUpdate): YouTubeFollow = send("PATCH", "/youtube/follows/$id", body)
    suspend fun youtubeUnfollow(id: String) { sendNoContent("DELETE", "/youtube/follows/$id") }
    suspend fun youtubeRefresh(): YouTubeRefresh = post("/youtube/refresh", emptyMap<String, String>())
    suspend fun youtubeQueue(limit: Int = 50): List<YouTubeVideo> = get("/youtube/queue?limit=$limit")
    suspend fun youtubeProgress(videoId: String, status: String) {
        sendNoContent("POST", "/youtube/videos/$videoId/progress", YouTubeProgress(status))
    }

    private fun enc(v: String): String = java.net.URLEncoder.encode(v, "UTF-8")

    private suspend inline fun <reified B, reified T> send(method: String, path: String, body: B): T {
        val rb = if (body == null) null else json.encodeToString(body).toRequestBody(JSON)
        return execute(builder(path).method(method, rb ?: if (method == "DELETE") null else "{}".toRequestBody(JSON)).build())
    }

    private suspend inline fun <reified B> sendNoContent(method: String, path: String, body: B) {
        val rb = if (body == null) null else json.encodeToString(body).toRequestBody(JSON)
        executeRaw(builder(path).method(method, rb).build())
    }

    private suspend fun sendNoContent(method: String, path: String) {
        executeRaw(builder(path).method(method, null).build())
    }

    private suspend inline fun <reified T> get(path: String, headers: Map<String, String> = emptyMap()): T =
        execute(builder(path, headers).get().build())

    private suspend inline fun <reified B, reified T> post(path: String, body: B): T =
        execute(builder(path).post(json.encodeToString(body).toRequestBody(JSON)).build())

    private fun builder(path: String, headers: Map<String, String> = emptyMap()): Request.Builder {
        val b = Request.Builder().url(base + path).header("X-Client", CLIENT_ID)
        token?.let { b.header("Authorization", "Bearer $it") }
        profileId?.let { b.header("X-Profile-Id", it) }
        headers.forEach { (k, v) -> b.header(k, v) }
        return b
    }

    private suspend inline fun <reified T> execute(request: Request): T =
        json.decodeFromString<T>(executeRaw(request))

    private suspend fun executeRaw(request: Request): String = withContext(Dispatchers.IO) {
        client.newCall(request).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val err = runCatching { json.decodeFromString<ApiErrorBody>(text).error }.getOrNull()
                throw ApiException(resp.code, err?.code ?: "http_${resp.code}", err?.message ?: "Request failed (${resp.code})")
            }
            text
        }
    }

    companion object {
        const val CLIENT_ID = "android_tv/0.3.0"
        private val JSON = "application/json".toMediaType()
        val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }
        private val defaultClient = OkHttpClient.Builder()
            .connectTimeout(5, TimeUnit.SECONDS)
            .readTimeout(15, TimeUnit.SECONDS)
            .build()
    }
}
