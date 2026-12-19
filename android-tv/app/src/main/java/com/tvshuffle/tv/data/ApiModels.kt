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
    /** Set when the episode is another show's (franchise channels, crossover parts). */
    val show: String? = null,
    @SerialName("image_url") val imageUrl: String? = null,
) {
    fun label(): String = (show?.let { "$it " } ?: "") + if (episode != null) "S${season}E$episode" else "S$season special"
}

@Serializable
data class FranchiseShow(val id: String, val title: String)

@Serializable
data class Franchise(
    val id: String,
    val name: String,
    val shows: List<FranchiseShow> = emptyList(),
    @SerialName("episode_count") val episodeCount: Int = 0,
    @SerialName("has_story_order") val hasStoryOrder: Boolean = false,
)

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
data class ShowOut(
    val id: String, val title: String, val network: String? = null, @SerialName("episode_count") val episodeCount: Int = 0,
    @SerialName("poster_url") val posterUrl: String? = null, @SerialName("backdrop_url") val backdropUrl: String? = null,
)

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
data class ReorderRequest(@SerialName("item_ids") val itemIds: List<String>)

@Serializable
data class ChannelItemIn(
    @SerialName("source_id") val sourceId: String,
    @SerialName("source_type") val sourceType: String = "show",
    @SerialName("chronology_mode") val chronologyMode: String = "broadcast",
)

@Serializable
data class ChannelItem(
    val id: String,
    @SerialName("source_id") val sourceId: String,
    val title: String,
    val status: String = "active",
    @SerialName("source_type") val sourceType: String = "show",
    @SerialName("next_episode") val nextEpisode: EpisodeBrief? = null,
    val finished: Boolean = false,
    @SerialName("next_video_title") val nextVideoTitle: String? = null,
    @SerialName("image_url") val imageUrl: String? = null,
)

@Serializable
data class ScheduleIn(
    val kind: String = "nightly",
    @SerialName("start_time_local") val startTimeLocal: String = "20:00",
    @SerialName("days_of_week") val daysOfWeek: Int = 127,
)

@Serializable
data class ScheduleUpdate(@SerialName("start_time_local") val startTimeLocal: String? = null, val kind: String? = null)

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
    val type: String = "episode",
    val id: String,
    val show: String,
    val season: Int? = null,
    val episode: Int? = null,
    val title: String? = null,
    @SerialName("runtime_minutes") val runtimeMinutes: Int? = null,
    val provider: String? = null,
    @SerialName("provider_name") val providerName: String? = null,
    @SerialName("youtube_video_id") val youtubeVideoId: String? = null,
    @SerialName("thumbnail_url") val thumbnailUrl: String? = null,
    @SerialName("poster_url") val posterUrl: String? = null,
    @SerialName("backdrop_url") val backdropUrl: String? = null,
) {
    /** Wide (16:9) picture for cards: the episode still, else the show's background art, else its poster. */
    val wideArt: String? get() = thumbnailUrl ?: backdropUrl ?: posterUrl
    val isYouTube: Boolean get() = type == "youtube_video"

    /** "Survivor S1E1" for episodes; the channel name for YouTube videos (the video title is shown separately). */
    fun label(): String = when {
        isYouTube -> "$show (YouTube)"
        episode != null -> "$show S${season}E$episode"
        else -> "$show S${season ?: 0} special"
    }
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
    /** The channel has no set time: show "Next" instead of a clock time. */
    val anytime: Boolean = false,
    /** Part of a binge (one show back to back); the TV shows a "Stop binge" button. */
    val binge: Boolean = false,
)

@Serializable
data class BingeIn(@SerialName("source_type") val sourceType: String, @SerialName("source_id") val sourceId: String)

@Serializable
data class BingeOut(val active: Boolean, val title: String? = null)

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
    @SerialName("youtube_video_id") val youtubeVideoId: String? = null,
    val uri: String? = null,
    @SerialName("link_level") val linkLevel: String? = null,
    val verified: Boolean = false,
    val instructions: Map<String, kotlinx.serialization.json.JsonElement>? = null,
) {
    fun instructionText(): String? = (instructions?.get("text") as? kotlinx.serialization.json.JsonPrimitive)?.content
}

@Serializable
data class PlaybackResolve(val plans: List<PlaybackPlan>, @SerialName("capability_summary") val capabilitySummary: String)

@Serializable
data class SessionStart(
    @SerialName("item_type") val itemType: String? = null,
    @SerialName("item_id") val itemId: String,
    @SerialName("slot_id") val slotId: String? = null,
    @SerialName("plan_type") val planType: String,
)

@Serializable
data class SessionOut(@SerialName("session_id") val sessionId: String)

@Serializable
data class SessionOutcome(val outcome: String, @SerialName("reported_by") val reportedBy: String = "user")

@Serializable
data class HistoryMark(@SerialName("item_type") val itemType: String = "episode", @SerialName("item_id") val itemId: String, val status: String)

@Serializable
data class ProviderInfo(val slug: String, val name: String, val summary: String = "")


// ---------- YouTube (Phase 3) ----------
@Serializable
data class YouTubeStatus(
    val configured: Boolean,
    val connected: Boolean,
    val follows: Int = 0,
    @SerialName("last_checked") val lastChecked: String? = null,
    @SerialName("quota_note") val quotaNote: String = "",
)

@Serializable
data class YouTubeSignIn(
    @SerialName("user_code") val userCode: String,
    @SerialName("verification_url") val verificationUrl: String,
    @SerialName("expires_in") val expiresIn: Int,
    val interval: Int,
)

@Serializable
data class YouTubeSignInPoll(val status: String)

@Serializable
data class YouTubeChannel(
    val id: String,
    @SerialName("youtube_id") val youtubeId: String,
    val title: String,
    @SerialName("thumbnail_url") val thumbnailUrl: String? = null,
    val followed: Boolean = false,
)

@Serializable
data class YouTubeFollowIn(@SerialName("youtube_id") val youtubeId: String? = null, val handle: String? = null)

@Serializable
data class YouTubeFollowUpdate(@SerialName("exclude_shorts") val excludeShorts: Boolean? = null)

@Serializable
data class YouTubeFollow(
    val id: String,
    val channel: YouTubeChannel,
    @SerialName("sort_order") val sortOrder: String = "newest",
    @SerialName("exclude_shorts") val excludeShorts: Boolean = true,
    @SerialName("max_videos") val maxVideos: Int = 10,
    val active: Boolean = true,
    val queued: Int = 0,
)

@Serializable
data class YouTubeVideo(
    val id: String,
    @SerialName("youtube_id") val youtubeId: String,
    val title: String,
    @SerialName("channel_id") val channelId: String,
    val channel: String,
    @SerialName("published_at") val publishedAt: String,
    @SerialName("duration_seconds") val durationSeconds: Int? = null,
    @SerialName("is_short") val isShort: Boolean = false,
    @SerialName("thumbnail_url") val thumbnailUrl: String? = null,
    val status: String = "unwatched",
)

@Serializable
data class YouTubeProgress(val status: String)

@Serializable
data class YouTubeRefresh(@SerialName("new_videos") val newVideos: Int)
