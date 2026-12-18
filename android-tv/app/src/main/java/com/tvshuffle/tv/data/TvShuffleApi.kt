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

    private suspend inline fun <reified T> get(path: String, headers: Map<String, String> = emptyMap()): T =
        execute(builder(path, headers).get().build())

    private suspend inline fun <reified B, reified T> post(path: String, body: B): T =
        execute(builder(path).post(json.encodeToString(body).toRequestBody(JSON)).build())

    private fun builder(path: String, headers: Map<String, String> = emptyMap()): Request.Builder {
        val b = Request.Builder().url(base + path).header("X-Client", CLIENT_ID)
        token?.let { b.header("Authorization", "Bearer $it") }
        headers.forEach { (k, v) -> b.header(k, v) }
        return b
    }

    private suspend inline fun <reified T> execute(request: Request): T = withContext(Dispatchers.IO) {
        client.newCall(request).execute().use { resp ->
            val text = resp.body?.string().orEmpty()
            if (!resp.isSuccessful) {
                val err = runCatching { json.decodeFromString<ApiErrorBody>(text).error }.getOrNull()
                throw ApiException(resp.code, err?.code ?: "http_${resp.code}", err?.message ?: "Request failed (${resp.code})")
            }
            json.decodeFromString<T>(text)
        }
    }

    companion object {
        const val CLIENT_ID = "android_tv/0.1.0"
        private val JSON = "application/json".toMediaType()
        val json = Json { ignoreUnknownKeys = true; explicitNulls = false; encodeDefaults = true }
        private val defaultClient = OkHttpClient.Builder()
            .connectTimeout(5, TimeUnit.SECONDS)
            .readTimeout(15, TimeUnit.SECONDS)
            .build()
    }
}
