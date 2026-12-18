package com.tvshuffle.tv.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Mirrors shared/openapi.yaml (v1). Unknown fields are ignored so additive API changes don't break the app.

@Serializable
data class Branding(
    val name: String,
    val tagline: String,
    val colors: Map<String, String> = emptyMap(),
    @SerialName("logo_url") val logoUrl: String? = null,
)

@Serializable
data class PairStartRequest(
    val platform: String,
    val model: String? = null,
    @SerialName("os_version") val osVersion: String? = null,
    @SerialName("app_version") val appVersion: String? = null,
)

@Serializable
data class PairStartResponse(
    @SerialName("pairing_id") val pairingId: String,
    val code: String,
    @SerialName("poll_secret") val pollSecret: String,
    @SerialName("expires_at") val expiresAt: String,
    @SerialName("poll_interval_s") val pollIntervalS: Int,
)

@Serializable
data class PairPollResponse(
    val status: String,
    @SerialName("device_token") val deviceToken: String? = null,
    @SerialName("device_id") val deviceId: String? = null,
)

@Serializable
data class Profile(
    val id: String,
    val name: String,
    val avatar: String? = null,
    @SerialName("is_kids") val isKids: Boolean = false,
    val timezone: String = "America/New_York",
    @SerialName("has_pin") val hasPin: Boolean = false,
)

@Serializable
data class Account(val id: String, @SerialName("display_name") val displayName: String)

@Serializable
data class DeviceInfo(val id: String, val name: String? = null, val platform: String)

@Serializable
data class Me(val account: Account, val device: DeviceInfo, val profiles: List<Profile>)

@Serializable
data class PinRequest(val pin: String)

@Serializable
data class ApiErrorBody(val error: ApiErrorDetail)

@Serializable
data class ApiErrorDetail(val code: String, val message: String)

// ---------- Phase 2: library, channels, guide, playback ----------

@Serializable
data class EpisodeBrief(
    val id: String,
    val season: Int,
    val episode: Int? = null,
    val title: String? = null,
    @SerialName("runtime_minutes") val runtimeMinutes: Int? = null,
) {
    fun label(): String = if (episode != null) "S${season}E$episode" else "S$season special"
}

@Serializable
data class ShowCandidate(
    @SerialName("external_id") val externalId: Int,
    val title: String,
    @SerialName("year_start") val yearStart: Int? = null,
    val network: String? = null,
    val overview: String? = null,
    @SerialName("suggested_provider") val suggestedProvider: String? = null,
    @SerialName("in_library") val inLibrary: Boolean = false,
)

@Serializable
data class CatalogSearch(val results: List<ShowCandidate>, val attribution: String = "")

@Serializable
data class ShowRef(val source: String = "tvmaze", val id: Int)

@Serializable
data class LibraryAdd(
    @SerialName("show_external") val showExternal: ShowRef,
    @SerialName("preferred_provider") val preferredProvider: String? = null,
)

@Serializable
data class LibraryUpdate(@SerialName("preferred_provider") val preferredProvider: String)

@Serializable
data class ShowOut(val id: String, val title: String, val network: String? = null, @SerialName("episode_count") val episodeCount: Int = 0)

@Serializable
data class LibraryEntry(
    val id: String,
    val show: ShowOut,
    @SerialName("preferred_provider") val preferredProvider: String? = null,
    val status: String = "active",
    @SerialName("watched_count") val watchedCount: Int = 0,
    @SerialName("next_episode") val nextEpisode: EpisodeBrief? = null,
)

@Serializable
data class ChannelItemIn(@SerialName("source_id") val sourceId: String)

@Serializable
data class ChannelItem(
    val id: String,
    @SerialName("source_id") val sourceId: String,
    val title: String,
    val status: String = "active",
    @SerialName("next_episode") val nextEpisode: EpisodeBrief? = null,
    val finished: Boolean = false,
)

@Serializable
data class ScheduleIn(
    val kind: String = "nightly",
    @SerialName("start_time_local") val startTimeLocal: String = "20:00",
    @SerialName("days_of_week") val daysOfWeek: Int = 127,
)

@Serializable
data class ScheduleUpdate(@SerialName("start_time_local") val startTimeLocal: String)

@Serializable
data class ScheduleOut(
    val id: String,
    val kind: String,
    @SerialName("start_time_local") val startTimeLocal: String,
    @SerialName("days_of_week") val daysOfWeek: Int,
    @SerialName("paused_from") val pausedFrom: String? = null,
)

@Serializable
data class ChannelIn(val name: String, @SerialName("rotation_rule") val rotationRule: String = "round_robin", val schedule: ScheduleIn? = null)

@Serializable
data class Channel(
    val id: String,
    val name: String,
    @SerialName("rotation_rule") val rotationRule: String,
    val status: String,
    val items: List<ChannelItem> = emptyList(),
    val schedules: List<ScheduleOut> = emptyList(),
    @SerialName("next_start") val nextStart: String? = null,
)

@Serializable
data class SlotItem(
    val id: String,
    val show: String,
    val season: Int,
    val episode: Int? = null,
    val title: String? = null,
    @SerialName("runtime_minutes") val runtimeMinutes: Int? = null,
    val provider: String? = null,
    @SerialName("provider_name") val providerName: String? = null,
) {
    fun label(): String = "$show " + if (episode != null) "S${season}E$episode" else "S$season special"
}

@Serializable
data class Slot(
    val id: String,
    @SerialName("channel_id") val channelId: String,
    val channel: String,
    @SerialName("starts_at") val startsAt: String,
    @SerialName("ends_at_estimated") val endsAt: String,
    val item: SlotItem,
    val state: String,
)

@Serializable
data class Guide(val slots: List<Slot>)

@Serializable
data class HomeChannel(val id: String, val name: String, @SerialName("next_start") val nextStart: String? = null)

@Serializable
data class PendingConfirmation(@SerialName("session_id") val sessionId: String, val title: String)

@Serializable
data class Home(
    val now: Slot? = null,
    @SerialName("up_next") val upNext: List<Slot> = emptyList(),
    val channels: List<HomeChannel> = emptyList(),
    @SerialName("pending_confirmation") val pendingConfirmation: PendingConfirmation? = null,
    val timezone: String = "America/New_York",
)

@Serializable
data class PlaybackPlan(
    val type: String,
    @SerialName("android_package") val androidPackage: String? = null,
    val verified: Boolean = false,
    val instructions: Map<String, kotlinx.serialization.json.JsonElement>? = null,
) {
    fun instructionText(): String? = (instructions?.get("text") as? kotlinx.serialization.json.JsonPrimitive)?.content
}

@Serializable
data class PlaybackResolve(val plans: List<PlaybackPlan>, @SerialName("capability_summary") val capabilitySummary: String)

@Serializable
data class SessionStart(
    @SerialName("item_type") val itemType: String = "episode",
    @SerialName("item_id") val itemId: String,
    @SerialName("slot_id") val slotId: String? = null,
    @SerialName("plan_type") val planType: String,
)

@Serializable
data class SessionOut(@SerialName("session_id") val sessionId: String)

@Serializable
data class SessionOutcome(val outcome: String)

@Serializable
data class HistoryMark(@SerialName("item_type") val itemType: String = "episode", @SerialName("item_id") val itemId: String, val status: String)

@Serializable
data class ProviderInfo(val slug: String, val name: String, val summary: String = "")
