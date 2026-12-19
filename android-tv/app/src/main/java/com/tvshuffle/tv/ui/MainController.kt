package com.tvshuffle.tv.ui

import android.content.Context
import android.content.Intent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.tvshuffle.tv.autopilot.Autopilot
import com.tvshuffle.tv.autopilot.Handoff
import com.tvshuffle.tv.data.ApiException
import com.tvshuffle.tv.data.Channel
import com.tvshuffle.tv.data.Franchise
import com.tvshuffle.tv.data.Home
import com.tvshuffle.tv.data.LibraryEntry
import com.tvshuffle.tv.data.PendingConfirmation
import com.tvshuffle.tv.data.ProviderInfo
import com.tvshuffle.tv.data.SessionStart
import com.tvshuffle.tv.data.ShowCandidate
import com.tvshuffle.tv.data.Slot
import com.tvshuffle.tv.data.TvShuffleApi
import com.tvshuffle.tv.data.YouTubeChannel
import com.tvshuffle.tv.data.YouTubeFollow
import com.tvshuffle.tv.data.YouTubeFollowUpdate
import com.tvshuffle.tv.data.YouTubeStatus
import com.tvshuffle.tv.data.YouTubeVideo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.temporal.ChronoUnit

/** The YouTube app for Android TV / Google TV (opened with a standard youtube.com link). */
const val YOUTUBE_PACKAGE = "com.google.android.youtube.tv"
const val UP_NEXT_SECONDS = 10

enum class Tab(val label: String) { Home("Home"), Shows("My Shows"), Channels("My Channels"), YouTube("YouTube"), Schedule("Schedule") }

/** One video in TVShuffle's own player. */
data class PlayItem(val itemId: String, val youtubeId: String, val title: String, val channelTitle: String)

/**
 * What the in-app player is doing. Queue mode plays the YouTube queue in order; channel mode plays a TVShuffle
 * channel's programs and asks the server for the next one each time a video ends.
 */
data class PlayerState(
    val current: PlayItem,
    val queue: List<PlayItem> = emptyList(),
    val index: Int = 0,
    val channelId: String? = null,
    val sessionId: String? = null,
)

sealed interface Overlay {
    data class Confirm(val pending: PendingConfirmation) : Overlay
    data class Manual(val title: String, val text: String, val summary: String) : Overlay
    data class PickProvider(val entry: LibraryEntry, val providers: List<ProviderInfo>) : Overlay
    data class PickShow(val channel: Channel, val options: List<LibraryEntry>) : Overlay
    data class PickTime(val channel: Channel) : Overlay
    data object NewChannel : Overlay
    /** TVShuffle Auto: a short countdown before the next program opens, so you can see what's next or stop. */
    data class UpNext(val title: String, val where: String) : Overlay
    data class Search(val query: String, val results: List<ShowCandidate>, val busy: Boolean = false, val error: String? = null) : Overlay
    data class YouTubeSignIn(val code: String? = null, val url: String? = null, val note: String? = null) : Overlay
    data class YouTubeSubs(val channels: List<YouTubeChannel>, val busy: Boolean = false) : Overlay
    data class PickYouTube(val channel: Channel, val options: List<YouTubeFollow>) : Overlay
    data class PickFranchise(val channel: Channel, val options: List<Franchise>) : Overlay
}

/** Holds the main screens' state. All decisions about what plays next come from the backend. */
class MainController(
    private val api: TvShuffleApi,
    private val scope: CoroutineScope,
    private val platform: String,
    private val prefs: android.content.SharedPreferences? = null,
) {
    /**
     * Where YouTube videos play. The YouTube app plays smoothly on every box; TVShuffle's own player moves on by
     * itself but can stutter on slower TVs. TVShuffle Auto notices the end in the YouTube app too.
     */
    var youtubeInApp by mutableStateOf(prefs?.getBoolean("youtube_in_app", false) ?: false)
        private set

    fun toggleYouTubePlayer() {
        youtubeInApp = !youtubeInApp
        prefs?.edit()?.putBoolean("youtube_in_app", youtubeInApp)?.apply()
    }

    var tab by mutableStateOf(Tab.Home)
    var home by mutableStateOf<Home?>(null)
    var library by mutableStateOf<List<LibraryEntry>>(emptyList())
    var channels by mutableStateOf<List<Channel>>(emptyList())
    var guide by mutableStateOf<List<Slot>>(emptyList())
    var overlay by mutableStateOf<Overlay?>(null)
    var message by mutableStateOf<String?>(null)
    var timezone by mutableStateOf("America/New_York")
    var ytStatus by mutableStateOf<YouTubeStatus?>(null)
    var ytFollows by mutableStateOf<List<YouTubeFollow>>(emptyList())
    var ytQueue by mutableStateOf<List<YouTubeVideo>>(emptyList())
    private var playerState by mutableStateOf<PlayerState?>(null)
    /** Setting this drives the full-screen player activity through PlayerBridge. */
    var player: PlayerState?
        get() = playerState
        set(value) { playerState = value; PlayerBridge.videoId.value = value?.current?.youtubeId }
    private var dismissedSession: String? = null
    private var signInJob: Job? = null

    private fun launchSafe(block: suspend () -> Unit) = scope.launch {
        try { message = null; block() } catch (e: ApiException) { message = e.message } catch (e: Exception) {
            message = "Can't reach the TVShuffle server. Is it running on your PC?"
        }
    }

    fun select(t: Tab) { tab = t; refresh() }

    fun refresh() = when (tab) {
        Tab.Home -> refreshHome()
        Tab.Shows -> launchSafe { library = api.library() }
        Tab.Channels -> launchSafe { channels = api.channels(); library = api.library() }
        Tab.YouTube -> refreshYouTube()
        Tab.Schedule -> launchSafe {
            val now = Instant.now()
            guide = api.guide(now.toString(), now.plus(2, ChronoUnit.DAYS).toString()).slots
        }
    }

    fun refreshHome() = launchSafe {
        val h = api.home()
        home = h
        timezone = h.timezone
        val p = h.pendingConfirmation
        if (p != null && p.sessionId != dismissedSession && overlay == null) overlay = Overlay.Confirm(p)
    }

    // ---------- watching ----------
    fun watch(context: Context, slot: Slot) = launchSafe {
        val r = api.resolve(slot.item.id, platform)
        for (plan in r.plans) {
            if (plan.type == "in_app" && plan.youtubeVideoId != null && !youtubeInApp) {
                val sess = api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "deep_link"))
                if (Autopilot.enabled) {
                    Autopilot.begin(context, Handoff(sess.sessionId, slot.channelId, YOUTUBE_PACKAGE, slot.item.title ?: slot.item.show,
                        slot.item.runtimeMinutes ?: 15, System.currentTimeMillis()))
                }
                openYouTubeApp(context, plan.youtubeVideoId)
                return@launchSafe
            }
            if (plan.type == "in_app" && plan.youtubeVideoId != null) {
                val sess = api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "in_app"))
                player = PlayerState(
                    current = PlayItem(slot.item.id, plan.youtubeVideoId, slot.item.title ?: slot.item.show, slot.item.show),
                    channelId = slot.channelId, sessionId = sess.sessionId,
                )
                return@launchSafe
            }
            if (plan.type == "deep_link" && plan.androidPackage != null && plan.uri != null) {
                // A service link saved on the PC admin page: open the show/episode page in the service's own app.
                // If the app can't take the link, fall through to the next plan (the plain app launch, as before).
                val intent = Intent(Intent.ACTION_VIEW, android.net.Uri.parse(plan.uri))
                    .setPackage(plan.androidPackage).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                if (intent.resolveActivity(context.packageManager) == null) continue
                val sess = api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "deep_link"))
                if (Autopilot.enabled) {
                    Autopilot.begin(context, Handoff(sess.sessionId, slot.channelId, plan.androidPackage, slot.item.label(),
                        slot.item.runtimeMinutes ?: 30, System.currentTimeMillis()))
                }
                message = "Opening ${slot.item.providerName ?: "the app"}: ${slot.item.label()}" +
                    (slot.item.title?.let { " ($it)" } ?: "")
                if (runCatching { context.startActivity(intent) }.isSuccess) return@launchSafe
                Autopilot.cancel(sess.sessionId)
                continue
            }
            if (plan.type == "open_app" && plan.androidPackage != null) {
                val pm = context.packageManager
                val intent = pm.getLeanbackLaunchIntentForPackage(plan.androidPackage)
                    ?: pm.getLaunchIntentForPackage(plan.androidPackage) ?: continue
                val sess = api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "open_app"))
                if (Autopilot.enabled) {
                    Autopilot.begin(context, Handoff(sess.sessionId, slot.channelId, plan.androidPackage, slot.item.label(),
                        slot.item.runtimeMinutes ?: 30, System.currentTimeMillis()))
                }
                message = "Opening ${slot.item.providerName ?: "the app"}: find ${slot.item.label()}" +
                    (slot.item.title?.let { " ($it)" } ?: "")
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                context.startActivity(intent)
                return@launchSafe
            }
            if (plan.type == "manual") {
                api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "manual"))
                overlay = Overlay.Manual(slot.item.label(), plan.instructionText() ?: slot.item.label(), r.capabilitySummary)
                return@launchSafe
            }
        }
    }

    /** Start a channel's next program now (and, in TVShuffle Auto, keep going by itself). */
    fun playChannel(context: Context, ch: Channel) = launchSafe {
        val slot = api.nextSlot(ch.id)
        if (slot == null) message = "Nothing left to play on ${ch.name}." else watch(context, slot)
    }

    /** TVShuffle Auto: the show we handed off to has ended. Record it, then start the channel's next program. */
    fun autoContinue(context: Context, channelId: String, finishedSession: String?) = launchSafe {
        overlay = null
        if (finishedSession != null && finishedSession.startsWith("queue:")) {
            continueQueue(context, finishedSession.removePrefix("queue:")); return@launchSafe
        }
        if (finishedSession != null) {
            dismissedSession = finishedSession
            runCatching { api.outcome(finishedSession, "completed", reportedBy = "player") }
        }
        val slot = api.nextSlot(channelId)
        if (slot == null) { message = "That's the end of the lineup."; refresh(); return@launchSafe }
        showUpNext(slot.item.label() + (slot.item.title?.let { " · $it" } ?: ""), "Next on ${slot.channel}") { watch(context, slot) }
    }

    fun answer(pending: PendingConfirmation, outcome: String?) = launchSafe {
        overlay = null
        if (outcome == null) { dismissedSession = pending.sessionId; return@launchSafe }
        Autopilot.cancel(pending.sessionId)
        api.outcome(pending.sessionId, outcome)
        refreshHome()
    }

    fun skip(slot: Slot) = launchSafe { api.skipSlot(slot.id); refresh() }

    /** Binge: this show (or franchise) back to back on Home. Stopping returns to the regular schedule. */
    fun binge(sourceType: String, sourceId: String) = launchSafe { api.startBinge(sourceType, sourceId); select(Tab.Home) }
    fun stopBinge() = launchSafe { api.stopBinge(); refresh() }

    // ---------- shows ----------
    fun openSearch() { overlay = Overlay.Search("", emptyList()) }

    fun search(q: String) = scope.launch {
        if (q.isBlank()) return@launch
        overlay = Overlay.Search(q, emptyList(), busy = true)
        overlay = try {
            val r = api.search(q).results
            Overlay.Search(q, r, error = if (r.isEmpty()) "No shows found for \"$q\"." else null)
        } catch (e: ApiException) {
            Overlay.Search(q, emptyList(), error = e.message)
        } catch (e: Exception) {
            Overlay.Search(q, emptyList(), error = "Can't reach the TVShuffle server. Is it running on your PC?")
        }
    }

    fun addShow(c: ShowCandidate) = launchSafe {
        api.addShow(c.externalId, null)
        message = "Added ${c.title}"
        val o = overlay
        if (o is Overlay.Search) overlay = o.copy(results = o.results.map { if (it.externalId == c.externalId) it.copy(inLibrary = true) else it })
        library = api.library()
    }

    fun removeShow(e: LibraryEntry) = launchSafe { api.removeShow(e.id); library = api.library() }

    fun pickProvider(e: LibraryEntry) = launchSafe { overlay = Overlay.PickProvider(e, api.providers(platform)) }

    fun setProvider(e: LibraryEntry, slug: String) = launchSafe { overlay = null; api.setProvider(e.id, slug); library = api.library() }

    // ---------- channels ----------
    /** New channels have no set time ("anytime") unless a time is chosen afterwards. */
    fun createChannel(name: String, time: String, kind: String = "anytime") = launchSafe {
        overlay = null
        api.createChannel(name.ifBlank { "My Channel" }, time, kind)
        channels = api.channels()
    }

    fun deleteChannel(c: Channel) = launchSafe { api.deleteChannel(c.id); channels = api.channels() }

    fun pickShow(c: Channel) = launchSafe {
        val lib = api.library()
        val inChannel = c.items.map { it.sourceId }.toSet()
        overlay = Overlay.PickShow(c, lib.filter { it.show.id !in inChannel })
    }

    fun addToChannel(c: Channel, e: LibraryEntry) = launchSafe { overlay = null; api.addToChannel(c.id, e.show.id); channels = api.channels() }

    fun removeFromChannel(c: Channel, itemId: String) = launchSafe { api.removeFromChannel(c.id, itemId); channels = api.channels() }

    /** Move a show up (-1) or down (+1) in the channel. The backend re-plans tonight right away. */
    fun moveInChannel(c: Channel, index: Int, delta: Int) {
        val target = index + delta
        if (target !in c.items.indices) return
        val ids = c.items.map { it.id }.toMutableList()
        ids.add(target, ids.removeAt(index))
        launchSafe {
            val updated = api.reorderChannel(c.id, ids)
            channels = channels.map { if (it.id == updated.id) updated else it }
        }
    }

    fun setAnytime(c: Channel) = launchSafe {
        overlay = null
        c.schedules.firstOrNull()?.let { api.setAnytime(it.id) }
        channels = api.channels()
    }

    fun setTime(c: Channel, time: String) = launchSafe {
        overlay = null
        c.schedules.firstOrNull()?.let { api.setStartTime(it.id, time) }
        channels = api.channels()
    }

    fun close() {
        if (overlay is Overlay.UpNext) { upNextStop(); return }
        overlay = null; signInJob?.cancel()
    }

    // ---------- Up next countdown (TVShuffle Auto) ----------
    var upNextSeconds by mutableStateOf(0)
    private var upNextJob: Job? = null
    private var upNextGo: (() -> Unit)? = null

    private fun showUpNext(title: String, where: String, go: () -> Unit) {
        upNextJob?.cancel()
        upNextGo = go
        overlay = Overlay.UpNext(title, where)
        upNextJob = scope.launch {
            for (sec in UP_NEXT_SECONDS downTo 1) { upNextSeconds = sec; delay(1_000) }
            upNextNow()
        }
    }

    fun upNextNow() {
        upNextJob?.cancel(); upNextJob = null
        if (overlay is Overlay.UpNext) overlay = null
        upNextGo?.invoke(); upNextGo = null
    }

    fun upNextStop() {
        upNextJob?.cancel(); upNextJob = null; upNextGo = null
        if (overlay is Overlay.UpNext) overlay = null
        message = "Stopped. Pick something to watch whenever you're ready."
        refresh()
    }

    // ---------- YouTube ----------
    fun refreshYouTube() = launchSafe {
        val st = api.youtubeStatus()
        ytStatus = st
        if (st.connected) {
            ytFollows = api.youtubeFollows()
            ytQueue = api.youtubeQueue()
        } else {
            ytFollows = emptyList(); ytQueue = emptyList()
        }
    }

    fun connectYouTube() {
        signInJob?.cancel()
        overlay = Overlay.YouTubeSignIn()
        signInJob = scope.launch {
            try {
                val start = api.youtubeSignIn()
                overlay = Overlay.YouTubeSignIn(start.userCode, start.verificationUrl)
                val until = System.currentTimeMillis() + start.expiresIn * 1000L
                while (System.currentTimeMillis() < until) {
                    delay(start.interval.coerceAtLeast(5) * 1000L)
                    when (api.youtubeSignInPoll().status) {
                        "connected" -> { overlay = null; refreshYouTube(); openSubscriptions(); return@launch }
                        "denied" -> { overlay = Overlay.YouTubeSignIn(note = "Sign-in was cancelled. Choose Connect to try again."); return@launch }
                        "expired" -> break
                    }
                }
                overlay = Overlay.YouTubeSignIn(note = "The code expired. Choose Connect to get a new one.")
            } catch (e: ApiException) {
                overlay = Overlay.YouTubeSignIn(note = e.message)
            } catch (e: Exception) {
                overlay = Overlay.YouTubeSignIn(note = "Can't reach the TVShuffle server. Is it running on your PC?")
            }
        }
    }

    fun disconnectYouTube() = launchSafe { api.youtubeDisconnect(); refreshYouTube() }

    fun openSubscriptions() = launchSafe {
        overlay = Overlay.YouTubeSubs(emptyList(), busy = true)
        overlay = Overlay.YouTubeSubs(api.youtubeSubscriptions())
    }

    fun follow(ch: YouTubeChannel) = launchSafe {
        api.youtubeFollow(ch.youtubeId)
        val o = overlay
        if (o is Overlay.YouTubeSubs) overlay = o.copy(channels = o.channels.map { if (it.id == ch.id) it.copy(followed = true) else it })
        ytFollows = api.youtubeFollows()
        ytQueue = api.youtubeQueue()
    }

    fun unfollow(f: YouTubeFollow) = launchSafe { api.youtubeUnfollow(f.id); refreshYouTube() }

    fun toggleShorts(f: YouTubeFollow) = launchSafe {
        api.youtubeUpdateFollow(f.id, YouTubeFollowUpdate(excludeShorts = !f.excludeShorts)); refreshYouTube()
    }

    fun checkNewVideos() = launchSafe {
        val r = api.youtubeRefresh()
        message = if (r.newVideos == 0) "No new videos" else "Found ${r.newVideos} new video${if (r.newVideos == 1) "" else "s"}"
        ytFollows = api.youtubeFollows(); ytQueue = api.youtubeQueue()
    }

    fun skipVideo(v: YouTubeVideo) = launchSafe { api.youtubeProgress(v.id, "skipped"); ytQueue = api.youtubeQueue() }

    fun playQueue(context: Context, start: Int = 0) {
        val items = ytQueue.map { PlayItem(it.id, it.youtubeId, it.title, it.channel) }
        if (items.isEmpty()) { message = "Nothing in your YouTube queue. Add channels or check for new videos."; return }
        val i = start.coerceIn(0, items.lastIndex)
        if (!youtubeInApp) {
            val v = ytQueue[i]
            if (Autopilot.enabled) {
                // channelId "" = queue mode: when the video ends, Autopilot comes back and opens the next one.
                Autopilot.begin(context, Handoff("queue:${v.id}", "", YOUTUBE_PACKAGE, v.title,
                    ((v.durationSeconds ?: 600) + 59) / 60, System.currentTimeMillis()))
            }
            launchSafe { api.youtubeProgress(v.id, "started") }
            openYouTubeApp(context, v.youtubeId)
            return
        }
        player = PlayerState(current = items[i], queue = items, index = i)
        launchSafe { api.youtubeProgress(items[i].itemId, "started") }
    }

    /** TVShuffle Auto, queue mode: the video ended in the YouTube app. Mark it watched and open the next one. */
    fun continueQueue(context: Context, finishedVideoId: String) = launchSafe {
        api.youtubeProgress(finishedVideoId, "completed")
        ytQueue = api.youtubeQueue()
        val next = ytQueue.firstOrNull()
        if (next == null) message = "That's everything in your YouTube queue."
        else showUpNext(next.title, "Next from ${next.channel}") { playQueue(context, 0) }
    }

    private fun openYouTubeApp(context: Context, youtubeId: String) {
        val uri = android.net.Uri.parse("https://www.youtube.com/watch?v=$youtubeId")
        val intent = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val installed = runCatching { context.packageManager.getPackageInfo(YOUTUBE_PACKAGE, 0) }.isSuccess
        if (installed) intent.setPackage(YOUTUBE_PACKAGE)
        runCatching { context.startActivity(intent) }.onFailure { message = "Couldn't open the YouTube app." }
    }

    fun pickYouTube(c: Channel) = launchSafe {
        val inChannel = c.items.map { it.sourceId }.toSet()
        overlay = Overlay.PickYouTube(c, api.youtubeFollows().filter { it.channel.id !in inChannel })
    }

    fun pickFranchise(c: Channel) = launchSafe {
        val inChannel = c.items.filter { it.sourceType == "franchise" }.map { it.sourceId }.toSet()
        overlay = Overlay.PickFranchise(c, api.franchises().filter { it.id !in inChannel })
    }

    /** mode "franchise" = in the order they aired (crossovers together); "story" = the saved story order. */
    fun addFranchiseToChannel(c: Channel, f: Franchise, mode: String) = launchSafe {
        overlay = null; api.addToChannel(c.id, f.id, "franchise", mode); channels = api.channels()
    }

    fun addYouTubeToChannel(c: Channel, f: YouTubeFollow) = launchSafe {
        overlay = null; api.addToChannel(c.id, f.channel.id, "youtube_channel"); channels = api.channels()
    }

    // ---------- the in-app player ----------
    /** The video played to the end: record it, then move on by itself. */
    fun onVideoEnded(context: Context) = launchSafe {
        val p = player ?: return@launchSafe
        if (p.sessionId != null) api.outcome(p.sessionId, "completed", reportedBy = "player")
        else api.youtubeProgress(p.current.itemId, "completed")
        advance(context, p)
    }

    /** Up on the remote: leave this video unfinished and go to the next one. */
    fun onNextPressed(context: Context) = launchSafe {
        val p = player ?: return@launchSafe
        if (p.sessionId != null) api.outcome(p.sessionId, "abandoned")
        advance(context, p)
    }

    fun onVideoError(context: Context, code: Int) = launchSafe {
        val p = player ?: return@launchSafe
        message = when (code) {
            101, 150 -> "\"${p.current.title}\" can't be played outside YouTube. Skipped it."
            else -> "YouTube couldn't play \"${p.current.title}\" (error $code). Skipped it."
        }
        if (p.sessionId != null) api.outcome(p.sessionId, "abandoned")
        else api.youtubeProgress(p.current.itemId, "skipped")
        advance(context, p)
    }

    fun exitPlayer() = launchSafe {
        val p = player ?: return@launchSafe
        player = null
        if (p.sessionId != null) api.outcome(p.sessionId, "partial", reportedBy = "player")
        refresh()
    }

    private suspend fun advance(context: Context, p: PlayerState) {
        if (p.channelId == null) {
            val next = p.index + 1
            if (next <= p.queue.lastIndex) {
                player = p.copy(current = p.queue[next], index = next)
                api.youtubeProgress(p.queue[next].itemId, "started")
            } else {
                player = null; message = "That's everything in your YouTube queue."; refresh()
            }
            return
        }
        val slot = api.nextSlot(p.channelId)
        if (slot == null) { player = null; message = "That's the end of tonight's lineup."; refresh(); return }
        if (slot.item.isYouTube && slot.item.youtubeVideoId != null) {
            val sess = api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "in_app"))
            player = p.copy(current = PlayItem(slot.item.id, slot.item.youtubeVideoId, slot.item.title ?: slot.item.show, slot.item.show),
                sessionId = sess.sessionId)
        } else {
            // Next up is a show on a streaming service: hand off as usual.
            player = null
            watch(context, slot)
        }
    }
}
