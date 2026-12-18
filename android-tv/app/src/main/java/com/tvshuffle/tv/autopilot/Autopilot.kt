package com.tvshuffle.tv.autopilot

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.provider.Settings
import com.tvshuffle.tv.BuildConfig
import com.tvshuffle.tv.MainActivity

/** A hand-off Autopilot is following: TVShuffle opened [packageName] for this session. */
data class Handoff(
    val sessionId: String,
    val channelId: String,
    val packageName: String,
    val title: String,
    val runtimeMinutes: Int,
    val startedAtMs: Long,
)

/**
 * TVShuffle Auto only. Remembers the current hand-off (it must survive the app being in the background) and
 * reports what Autopilot can do on this TV. Uses only standard Android features that the owner switches on.
 */
object Autopilot {
    const val EXTRA_CONTINUE_CHANNEL = "tvshuffle.continue_channel"
    const val EXTRA_FINISHED_SESSION = "tvshuffle.finished_session"
    private const val PREFS = "autopilot"
    private const val GIVE_UP_MS = 3 * 60 * 60 * 1000L

    @Volatile var lastStatus: String = "Idle"
    @Volatile private var appContext: Context? = null

    val enabled: Boolean get() = BuildConfig.AUTOPILOT

    fun begin(context: Context, h: Handoff) {
        if (!enabled) return
        appContext = context.applicationContext
        prefs(context).edit()
            .putString("session", h.sessionId).putString("channel", h.channelId).putString("package", h.packageName)
            .putString("title", h.title).putInt("runtime", h.runtimeMinutes).putLong("started", h.startedAtMs)
            .apply()
        lastStatus = "Watching for ${h.title} to end"
        MediaWatcher.instance?.rescan()
    }

    fun current(context: Context): Handoff? {
        val p = prefs(context)
        val session = p.getString("session", null) ?: return null
        val h = Handoff(session, p.getString("channel", "")!!, p.getString("package", "")!!, p.getString("title", "")!!,
            p.getInt("runtime", 30), p.getLong("started", 0))
        if (System.currentTimeMillis() - h.startedAtMs > GIVE_UP_MS) { clear(context); return null }
        return h
    }

    fun clear(context: Context) { prefs(context).edit().clear().apply() }

    /** The user answered "Did you finish?" themselves: stop following that hand-off. */
    fun cancel(sessionId: String) {
        val ctx = appContext ?: return
        if (current(ctx)?.sessionId == sessionId) { clear(ctx); lastStatus = "Idle"; MediaWatcher.instance?.rescan() }
    }

    /** Called by the watcher when the show ended: bring TVShuffle Auto back so it can start the next program. */
    fun finished(context: Context, h: Handoff) {
        clear(context)
        lastStatus = "${h.title} ended. Starting the next program."
        val intent = Intent(context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT)
            .putExtra(EXTRA_CONTINUE_CHANNEL, h.channelId)
            .putExtra(EXTRA_FINISHED_SESSION, h.sessionId)
        runCatching { context.startActivity(intent) }.onFailure { lastStatus = "Couldn't come back by itself: ${it.message}" }
    }

    fun hasNotificationAccess(context: Context): Boolean =
        (Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners") ?: "")
            .split(':').any { ComponentName.unflattenFromString(it)?.packageName == context.packageName }

    fun canComeBackByItself(context: Context): Boolean = Settings.canDrawOverlays(context)

    fun watcherComponent(context: Context) = ComponentName(context, MediaWatcher::class.java)

    /** One line for the Home screen, including the adb commands the owner needs if something is off. */
    fun setupHint(context: Context): String? {
        if (!enabled) return null
        val pkg = context.packageName
        val missing = buildList {
            if (!hasNotificationAccess(context)) add("adb shell cmd notification allow_listener $pkg/${MediaWatcher::class.java.name}")
            if (!canComeBackByItself(context)) add("adb shell appops set $pkg SYSTEM_ALERT_WINDOW allow")
        }
        return if (missing.isEmpty()) "Autopilot is on. $lastStatus"
        else "Autopilot needs two permissions. From the PC run: " + missing.joinToString("   and   ")
    }

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
}
