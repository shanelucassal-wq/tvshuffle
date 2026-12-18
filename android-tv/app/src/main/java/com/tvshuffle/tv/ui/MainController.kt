package com.tvshuffle.tv.ui

import android.content.Context
import android.content.Intent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.tvshuffle.tv.data.ApiException
import com.tvshuffle.tv.data.Channel
import com.tvshuffle.tv.data.Home
import com.tvshuffle.tv.data.LibraryEntry
import com.tvshuffle.tv.data.PendingConfirmation
import com.tvshuffle.tv.data.ProviderInfo
import com.tvshuffle.tv.data.SessionStart
import com.tvshuffle.tv.data.ShowCandidate
import com.tvshuffle.tv.data.Slot
import com.tvshuffle.tv.data.TvShuffleApi
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import java.time.Instant
import java.time.temporal.ChronoUnit

enum class Tab(val label: String) { Home("Home"), Shows("My Shows"), Channels("My Channels"), Schedule("Schedule") }

sealed interface Overlay {
    data class Confirm(val pending: PendingConfirmation) : Overlay
    data class Manual(val title: String, val text: String, val summary: String) : Overlay
    data class PickProvider(val entry: LibraryEntry, val providers: List<ProviderInfo>) : Overlay
    data class PickShow(val channel: Channel, val options: List<LibraryEntry>) : Overlay
    data class PickTime(val channel: Channel) : Overlay
    data object NewChannel : Overlay
    data class Search(val query: String, val results: List<ShowCandidate>, val busy: Boolean = false, val error: String? = null) : Overlay
}

/** Holds the main screens' state. All decisions about what plays next come from the backend. */
class MainController(private val api: TvShuffleApi, private val scope: CoroutineScope, private val platform: String) {
    var tab by mutableStateOf(Tab.Home)
    var home by mutableStateOf<Home?>(null)
    var library by mutableStateOf<List<LibraryEntry>>(emptyList())
    var channels by mutableStateOf<List<Channel>>(emptyList())
    var guide by mutableStateOf<List<Slot>>(emptyList())
    var overlay by mutableStateOf<Overlay?>(null)
    var message by mutableStateOf<String?>(null)
    var timezone by mutableStateOf("America/New_York")
    private var dismissedSession: String? = null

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
            if (plan.type == "open_app" && plan.androidPackage != null) {
                val pm = context.packageManager
                val intent = pm.getLeanbackLaunchIntentForPackage(plan.androidPackage)
                    ?: pm.getLaunchIntentForPackage(plan.androidPackage) ?: continue
                api.startSession(SessionStart(itemId = slot.item.id, slotId = slot.id, planType = "open_app"))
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

    fun answer(pending: PendingConfirmation, outcome: String?) = launchSafe {
        overlay = null
        if (outcome == null) { dismissedSession = pending.sessionId; return@launchSafe }
        api.outcome(pending.sessionId, outcome)
        refreshHome()
    }

    fun skip(slot: Slot) = launchSafe { api.skipSlot(slot.id); refresh() }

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
    fun createChannel(name: String, time: String) = launchSafe {
        overlay = null
        api.createChannel(name.ifBlank { "My Channel" }, time)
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

    fun setTime(c: Channel, time: String) = launchSafe {
        overlay = null
        c.schedules.firstOrNull()?.let { api.setStartTime(it.id, time) }
        channels = api.channels()
    }

    fun close() { overlay = null }
}
