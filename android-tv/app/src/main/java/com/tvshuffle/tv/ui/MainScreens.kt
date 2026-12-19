package com.tvshuffle.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.key
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.tv.material3.Button
import androidx.tv.material3.Card
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.OutlinedButton
import androidx.tv.material3.Text
import com.tvshuffle.tv.data.Channel
import com.tvshuffle.tv.data.LibraryEntry
import com.tvshuffle.tv.data.Slot
import com.tvshuffle.tv.data.YouTubeFollow
import com.tvshuffle.tv.data.YouTubeVideo
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

private val TIMES = listOf("17:00", "17:30", "18:00", "18:30", "19:00", "19:30", "20:00", "20:30", "21:00", "21:30", "22:00", "22:30", "23:00")

fun formatTime(iso: String, tz: String): String {
    val zone = runCatching { ZoneId.of(tz) }.getOrDefault(ZoneId.systemDefault())
    val t = OffsetDateTime.parse(iso).atZoneSameInstant(zone)
    val today = LocalDate.now(zone)
    val day = when (t.toLocalDate()) {
        today -> "Today"
        today.plusDays(1) -> "Tomorrow"
        else -> t.format(DateTimeFormatter.ofPattern("EEE"))
    }
    return "$day ${t.format(DateTimeFormatter.ofPattern("h:mm a"))}"
}

fun format24(hhmm: String): String {
    val (h, m) = hhmm.split(":").map { it.toInt() }
    val suffix = if (h >= 12) "PM" else "AM"
    val h12 = if (h % 12 == 0) 12 else h % 12
    return "$h12:${m.toString().padStart(2, '0')} $suffix"
}

@Composable
private fun Muted(text: String, modifier: Modifier = Modifier) {
    Text(text, color = MaterialTheme.colorScheme.onBackground.copy(alpha = 0.65f), modifier = modifier)
}

@Composable
private fun Heading(text: String) {
    Text(text, style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onBackground,
        modifier = Modifier.padding(top = 20.dp, bottom = 10.dp))
}

@Composable
fun MainScreen(c: MainController, profileName: String, onSwitchProfile: () -> Unit) {
    val playing = c.player != null
    val ctx = LocalContext.current
    LaunchedEffect(playing) {
        if (playing) {
            PlayerBridge.listener = object : PlayerBridge.Listener {
                override fun onEnded() { c.onVideoEnded(ctx) }
                override fun onError(code: Int) { c.onVideoError(ctx, code) }
                override fun onNext() { c.onNextPressed(ctx) }
                override fun onExit() { c.exitPlayer() }
            }
            PlayerBridge.show(ctx)
        }
    }
    val first = remember { FocusRequester() }
    Column(Modifier.fillMaxSize()) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(androidx.compose.ui.res.stringResource(com.tvshuffle.tv.R.string.brand_name),
                style = MaterialTheme.typography.headlineMedium, color = MaterialTheme.colorScheme.onBackground)
            Spacer(Modifier.width(32.dp))
            Tab.entries.forEachIndexed { i, t ->
                val mod = if (i == 0) Modifier.focusRequester(first) else Modifier
                val label = if (c.tab == t) "● ${t.label}" else t.label
                OutlinedButton(onClick = { c.select(t) }, modifier = mod.padding(end = 8.dp)) { Text(label) }
            }
            Spacer(Modifier.width(24.dp))
            Button(onClick = onSwitchProfile) { Text(profileName) }
        }
        c.message?.let { Muted(it, Modifier.padding(top = 8.dp)) }
        Box(Modifier.fillMaxSize()) {
            when (c.tab) {
                Tab.Home -> HomeTab(c)
                Tab.Shows -> ShowsTab(c)
                Tab.Channels -> ChannelsTab(c)
                Tab.YouTube -> YouTubeTab(c)
                Tab.Schedule -> ScheduleTab(c)
            }
        }
    }
    LaunchedEffect(Unit) { runCatching { first.requestFocus() } }
    c.overlay?.let { OverlayDialog(c, it) }
}

@Composable
private fun SlotCard(c: MainController, slot: Slot, big: Boolean = false) {
    val context = LocalContext.current
    Column(
        Modifier.widthIn(max = if (big) 900.dp else 380.dp)
            .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(14.dp)).padding(18.dp)
    ) {
        Muted((if (slot.anytime) "Next" else formatTime(slot.startsAt, c.timezone)) + " · ${slot.channel}")
        Text(slot.item.label(), style = if (big) MaterialTheme.typography.headlineMedium else MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Bold)
        slot.item.title?.let { Text(it, color = MaterialTheme.colorScheme.onSurface) }
        Muted(slot.item.providerName?.let { "On $it" } ?: "No service chosen")
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(onClick = { c.watch(context, slot) }) { Text("Watch") }
            OutlinedButton(onClick = { c.skip(slot) }) { Text("Skip") }
        }
    }
}

@Composable
private fun HomeTab(c: MainController) {
    LaunchedEffect(Unit) { c.refreshHome() }
    val h = c.home
    val hint = com.tvshuffle.tv.autopilot.Autopilot.setupHint(LocalContext.current)
    LazyColumn {
        item {
            hint?.let { Text(it, color = MaterialTheme.colorScheme.secondary, modifier = Modifier.padding(top = 8.dp)) }
            Heading("Now")
            if (h?.now != null) SlotCard(c, h.now, big = true)
            else Muted("Nothing scheduled yet. Add shows in My Shows, then make a channel in My Channels.")
        }
        if (!h?.upNext.isNullOrEmpty()) item {
            Heading("Up next")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(14.dp)) { items(h!!.upNext, key = { it.id }) { SlotCard(c, it) } }
        }
        if (!h?.channels.isNullOrEmpty()) item {
            Heading("Your channels")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                items(h!!.channels, key = { it.id }) { ch ->
                    Card(onClick = { c.select(Tab.Channels) }, modifier = Modifier.size(260.dp, 100.dp)) {
                        Column(Modifier.padding(14.dp)) {
                            Text(ch.name, style = MaterialTheme.typography.titleMedium)
                            Text(ch.nextStart?.let { "Next: " + formatTime(it, c.timezone) } ?: "Nothing scheduled",
                                style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ShowsTab(c: MainController) {
    LaunchedEffect(Unit) { c.refresh() }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Heading("My Shows")
                Spacer(Modifier.width(20.dp))
                Button(onClick = { c.openSearch() }) { Text("Add a show") }
            }
            if (c.library.isEmpty()) Muted("No shows yet. Choose \"Add a show\" to search.")
        }
        items(c.library, key = { it.id }) { e -> ShowRow(c, e) }
        item { Muted("Show data from TVmaze (tvmaze.com), CC BY-SA 4.0", Modifier.padding(top = 16.dp)) }
    }
}

@Composable
private fun ShowRow(c: MainController, e: LibraryEntry) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(e.show.title, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface)
            Muted(
                (e.nextEpisode?.let { "Next: ${it.label()}" + (it.title?.let { t -> " · $t" } ?: "") } ?: "All caught up") +
                    " · ${e.watchedCount}/${e.show.episodeCount} watched"
            )
        }
        OutlinedButton(onClick = { c.pickProvider(e) }) { Text(e.preferredProvider?.let { providerLabel(it) } ?: "Choose service") }
        Spacer(Modifier.width(8.dp))
        OutlinedButton(onClick = { c.removeShow(e) }) { Text("Remove") }
    }
}

private fun providerLabel(slug: String) = slug.replace("_plus", "+").replace('_', ' ').replaceFirstChar { it.uppercase() }

@Composable
private fun ChannelsTab(c: MainController) {
    LaunchedEffect(Unit) { c.refresh() }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(14.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Heading("My Channels")
                Spacer(Modifier.width(20.dp))
                Button(onClick = { c.overlay = Overlay.NewChannel }) { Text("New channel") }
            }
            if (c.channels.isEmpty()) Muted("Make a channel, add a few shows, and TVShuffle plans your nights.")
        }
        items(c.channels, key = { it.id }) { ch -> ChannelBlock(c, ch) }
    }
}

@Composable
private fun ChannelBlock(c: MainController, ch: Channel) {
    Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(16.dp)) {
        val sched = ch.schedules.firstOrNull()
        Text(ch.name, style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onSurface)
        Muted(sched?.let {
            (if (it.kind == "anytime") "Anytime (no set time)" else "Every night at ${format24(it.startTimeLocal)}") +
                if (it.pausedFrom != null) " (paused)" else ""
        } ?: "No schedule")
        if (ch.items.size > 1) Muted("Use ▲ and ▼ to change the order. Tonight's lineup updates right away.")
        ch.items.forEachIndexed { i, item ->
          key(item.id) {
            Row(Modifier.padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(onClick = { c.moveInChannel(ch, i, -1) }) { Text("▲") }
                Spacer(Modifier.width(6.dp))
                OutlinedButton(onClick = { c.moveInChannel(ch, i, +1) }) { Text("▼") }
                Spacer(Modifier.width(12.dp))
                Text("${i + 1}. ${item.title}", color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.width(340.dp))
                val next = if (item.sourceType == "youtube_channel") {
                    item.nextVideoTitle?.let { "Next: $it" } ?: "No new videos"
                } else if (item.finished) "Finished" else item.nextEpisode?.let { "Next: ${it.label()}" } ?: ""
                Muted(next, Modifier.width(300.dp))
                OutlinedButton(onClick = { c.removeFromChannel(ch, item.id) }) { Text("Remove") }
            }
          }
        }
        Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            val context = LocalContext.current
            Button(onClick = { c.playChannel(context, ch) }) { Text("Play channel") }
            OutlinedButton(onClick = { c.pickShow(ch) }) { Text("Add show") }
            OutlinedButton(onClick = { c.pickYouTube(ch) }) { Text("Add YouTube") }
            OutlinedButton(onClick = { c.pickFranchise(ch) }) { Text("Add franchise") }
        }
        Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            OutlinedButton(onClick = { c.overlay = Overlay.PickTime(ch) }) { Text("Time") }
            OutlinedButton(onClick = { c.deleteChannel(ch) }) { Text("Delete channel") }
        }
    }
}

@Composable
private fun ScheduleTab(c: MainController) {
    LaunchedEffect(Unit) { c.refresh() }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Heading("Next two days") }
        if (c.guide.isEmpty()) item { Muted("Nothing scheduled.") }
        items(c.guide, key = { it.id }) { s ->
            Card(onClick = { }, modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.padding(12.dp)) {
                    Text(if (s.anytime) "In line" else formatTime(s.startsAt, c.timezone), modifier = Modifier.width(220.dp))
                    Text(s.channel, modifier = Modifier.width(240.dp))
                    Text(s.item.label() + (s.item.title?.let { " · $it" } ?: ""), modifier = Modifier.weight(1f))
                    Text(if (s.state == "planned") (s.item.providerName ?: "") else s.state)
                }
            }
        }
    }
}

@Composable
private fun YouTubeTab(c: MainController) {
    LaunchedEffect(Unit) { c.refreshYouTube() }
    val st = c.ytStatus
    LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { Heading("YouTube") }
        when {
            st == null -> item { Muted("Loading…") }
            !st.configured -> item {
                Muted("YouTube isn't set up yet. On your PC, open the TVShuffle admin page and add the Google client (see the setup steps).")
            }
            !st.connected -> item {
                Column {
                    Muted("Connect your YouTube account to pick channels from your subscriptions.")
                    Button(onClick = { c.connectYouTube() }, modifier = Modifier.padding(top = 10.dp)) { Text("Connect YouTube") }
                }
            }
            else -> {
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        val ctx = LocalContext.current
                        Button(onClick = { c.playQueue(ctx) }) { Text("Play all") }
                        OutlinedButton(onClick = { c.toggleYouTubePlayer() }) {
                            Text(if (c.youtubeInApp) "Plays in: TVShuffle" else "Plays in: YouTube app")
                        }
                        OutlinedButton(onClick = { c.openSubscriptions() }) { Text("Add channels") }
                        OutlinedButton(onClick = { c.checkNewVideos() }) { Text("Check for new videos") }
                        OutlinedButton(onClick = { c.disconnectYouTube() }) { Text("Disconnect") }
                    }
                    Muted(if (c.youtubeInApp) "TVShuffle player: OK pauses, Right skips ahead, Left goes back, Up plays the next video, Back stops."
                        else if (com.tvshuffle.tv.autopilot.Autopilot.enabled) "Videos open in the YouTube app. When one ends, TVShuffle Auto opens the next."
                        else "Videos open in the YouTube app. Come back to TVShuffle for the next one.",
                        Modifier.padding(top = 8.dp))
                }
                item { Heading("Your channels") }
                if (c.ytFollows.isEmpty()) item { Muted("No channels yet. Choose \"Add channels\".") }
                items(c.ytFollows, key = { it.id }) { f -> FollowRow(c, f) }
                item { Heading("Up next") }
                if (c.ytQueue.isEmpty()) item { Muted("No unwatched videos.") }
                items(c.ytQueue.size) { i -> VideoRow(c, c.ytQueue[i], i) }
                item { Muted(st.quotaNote, Modifier.padding(top = 16.dp)) }
            }
        }
    }
}

@Composable
private fun FollowRow(c: MainController, f: YouTubeFollow) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(f.channel.title, color = MaterialTheme.colorScheme.onSurface)
            Muted("${f.queued} unwatched")
        }
        OutlinedButton(onClick = { c.toggleShorts(f) }) { Text(if (f.excludeShorts) "Shorts: off" else "Shorts: on") }
        Spacer(Modifier.width(8.dp))
        OutlinedButton(onClick = { c.unfollow(f) }) { Text("Remove") }
    }
}

private fun duration(sec: Int?): String = sec?.let { "%d:%02d".format(it / 60, it % 60) } ?: ""

@Composable
private fun VideoRow(c: MainController, v: YouTubeVideo, index: Int) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text(v.title, color = MaterialTheme.colorScheme.onSurface)
            Muted("${v.channel} · ${duration(v.durationSeconds)}" + if (v.status == "started" || v.status == "in_progress") " · started" else "")
        }
        val ctx = LocalContext.current
        Button(onClick = { c.playQueue(ctx, index) }) { Text("Play") }
        Spacer(Modifier.width(8.dp))
        OutlinedButton(onClick = { c.skipVideo(v) }) { Text("Skip") }
    }
}

// ---------- dialogs ----------
@Composable
private fun DialogBox(content: @Composable () -> Unit) {
    Column(
        Modifier.widthIn(min = 520.dp, max = 900.dp)
            .background(MaterialTheme.colorScheme.surface, RoundedCornerShape(16.dp))
            .border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(16.dp)).padding(24.dp)
    ) { content() }
}

@Composable
private fun DialogTitle(text: String) {
    Text(text, style = MaterialTheme.typography.headlineSmall, color = MaterialTheme.colorScheme.onSurface,
        modifier = Modifier.padding(bottom = 12.dp))
}

@Composable
private fun InputField(value: String, onChange: (String) -> Unit, onDone: () -> Unit, modifier: Modifier = Modifier) {
    BasicTextField(
        value = value, onValueChange = onChange, singleLine = true,
        textStyle = TextStyle(color = MaterialTheme.colorScheme.onSurface, fontSize = 22.sp),
        cursorBrush = SolidColor(MaterialTheme.colorScheme.secondary),
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { onDone() }),
        modifier = modifier.fillMaxWidth().background(MaterialTheme.colorScheme.background, RoundedCornerShape(8.dp))
            .border(2.dp, MaterialTheme.colorScheme.primary, RoundedCornerShape(8.dp)).padding(14.dp),
    )
}

@Composable
private fun OverlayDialog(c: MainController, o: Overlay) {
    val focus = remember(o) { FocusRequester() }
    Dialog(onDismissRequest = { c.close() }) {
        DialogBox {
            if (o !is Overlay.Search) c.message?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(bottom = 8.dp)) }
            when (o) {
                is Overlay.Confirm -> {
                    DialogTitle("Did you finish ${o.pending.title}?")
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Button(onClick = { c.answer(o.pending, "completed") }, modifier = Modifier.focusRequester(focus)) { Text("Yes, watched it") }
                        OutlinedButton(onClick = { c.answer(o.pending, "partial") }) { Text("Not finished") }
                        OutlinedButton(onClick = { c.answer(o.pending, "abandoned") }) { Text("Didn't watch") }
                        OutlinedButton(onClick = { c.answer(o.pending, null) }) { Text("Ask later") }
                    }
                }
                is Overlay.UpNext -> {
                    Muted(o.where)
                    DialogTitle("Up next: ${o.title}")
                    Muted("Starting in ${c.upNextSeconds} seconds", Modifier.padding(bottom = 12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Button(onClick = { c.upNextNow() }, modifier = Modifier.focusRequester(focus)) { Text("Play now") }
                        OutlinedButton(onClick = { c.upNextStop() }) { Text("Stop") }
                    }
                }
                is Overlay.Manual -> {
                    DialogTitle("Watch ${o.title}")
                    Text(o.text, color = MaterialTheme.colorScheme.onSurface, fontSize = 22.sp)
                    Muted(o.summary, Modifier.padding(vertical = 12.dp))
                    Button(onClick = { c.close() }, modifier = Modifier.focusRequester(focus)) { Text("OK") }
                }
                is Overlay.PickProvider -> {
                    DialogTitle("Where do you watch ${o.entry.show.title}?")
                    LazyColumn(Modifier.height(420.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(o.providers, key = { it.slug }) { p ->
                            val mod = if (p == o.providers.first()) Modifier.focusRequester(focus) else Modifier
                            OutlinedButton(onClick = { c.setProvider(o.entry, p.slug) }, modifier = mod) { Text(p.name) }
                        }
                    }
                }
                is Overlay.PickShow -> {
                    DialogTitle("Add a show to ${o.channel.name}")
                    if (o.options.isEmpty()) {
                        Muted("All your shows are already in this channel. Add more in My Shows.")
                        Button(onClick = { c.close() }, modifier = Modifier.focusRequester(focus)) { Text("OK") }
                    }
                    LazyColumn(Modifier.height(420.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(o.options, key = { it.id }) { e ->
                            val mod = if (e == o.options.first()) Modifier.focusRequester(focus) else Modifier
                            OutlinedButton(onClick = { c.addToChannel(o.channel, e) }, modifier = mod) { Text(e.show.title) }
                        }
                    }
                }
                is Overlay.PickTime -> {
                    DialogTitle("When should ${o.channel.name} play?")
                    LazyColumn(Modifier.height(420.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        item {
                            Button(onClick = { c.setAnytime(o.channel) }, modifier = Modifier.focusRequester(focus)) {
                                Text("Anytime (no set time)")
                            }
                        }
                        items(TIMES) { t ->
                            val mod = Modifier
                            OutlinedButton(onClick = { c.setTime(o.channel, t) }, modifier = mod) { Text(format24(t)) }
                        }
                    }
                }
                Overlay.NewChannel -> {
                    var name by remember { mutableStateOf("My Evening Channel") }
                    DialogTitle("New channel")
                    InputField(name, { name = it }, onDone = {}, modifier = Modifier.focusRequester(focus))
                    Muted("Plays whenever you press Play, in order. You can give it a set time afterwards.", Modifier.padding(vertical = 10.dp))
                    Button(onClick = { c.createChannel(name, "20:00") }) { Text("Create") }
                }
                is Overlay.YouTubeSignIn -> {
                    DialogTitle("Connect YouTube")
                    if (o.code != null) {
                        Text("On your phone or computer, go to", color = MaterialTheme.colorScheme.onSurface, fontSize = 22.sp)
                        Text(o.url ?: "google.com/device", color = MaterialTheme.colorScheme.secondary, fontSize = 30.sp, fontWeight = FontWeight.Bold)
                        Text("and enter this code:", color = MaterialTheme.colorScheme.onSurface, fontSize = 22.sp, modifier = Modifier.padding(top = 8.dp))
                        Text(o.code, color = MaterialTheme.colorScheme.secondary, fontSize = 44.sp, fontWeight = FontWeight.Bold)
                        Muted("Sign in with the Google account you use for YouTube. This screen updates by itself.", Modifier.padding(vertical = 10.dp))
                        OutlinedButton(onClick = { c.close() }, modifier = Modifier.focusRequester(focus)) { Text("Cancel") }
                    } else if (o.note != null) {
                        Text(o.note, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.padding(bottom = 12.dp))
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Button(onClick = { c.connectYouTube() }, modifier = Modifier.focusRequester(focus)) { Text("Connect") }
                            OutlinedButton(onClick = { c.close() }) { Text("Close") }
                        }
                    } else {
                        Muted("Asking Google for a code…")
                        OutlinedButton(onClick = { c.close() }, modifier = Modifier.focusRequester(focus)) { Text("Cancel") }
                    }
                }
                is Overlay.YouTubeSubs -> {
                    DialogTitle("Your YouTube subscriptions")
                    if (o.busy) Muted("Loading…")
                    else if (o.channels.isEmpty()) Muted("This account has no subscriptions.")
                    Button(onClick = { c.close(); c.refreshYouTube() }, modifier = Modifier.focusRequester(focus).padding(bottom = 10.dp)) { Text("Done") }
                    LazyColumn(Modifier.height(420.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(o.channels, key = { it.id }) { ch ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(ch.title, color = MaterialTheme.colorScheme.onSurface, modifier = Modifier.weight(1f))
                                if (ch.followed) Muted("Added") else OutlinedButton(onClick = { c.follow(ch) }) { Text("Add") }
                            }
                        }
                    }
                }
                is Overlay.PickYouTube -> {
                    DialogTitle("Add a YouTube channel to ${o.channel.name}")
                    if (o.options.isEmpty()) {
                        Muted("No YouTube channels to add. Add some on the YouTube screen first.")
                        Button(onClick = { c.close() }, modifier = Modifier.focusRequester(focus)) { Text("OK") }
                    }
                    LazyColumn(Modifier.height(420.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(o.options, key = { it.id }) { f ->
                            val mod = if (f == o.options.first()) Modifier.focusRequester(focus) else Modifier
                            OutlinedButton(onClick = { c.addYouTubeToChannel(o.channel, f) }, modifier = mod) { Text(f.channel.title) }
                        }
                    }
                }
                is Overlay.PickFranchise -> {
                    DialogTitle("Add a franchise to ${o.channel.name}")
                    if (o.options.isEmpty()) {
                        Muted("No franchises to add. Make one on your PC: open the admin page and choose Franchises.")
                        Button(onClick = { c.close() }, modifier = Modifier.focusRequester(focus)) { Text("OK") }
                    }
                    LazyColumn(Modifier.height(420.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(o.options, key = { it.id }) { f ->
                            val mod = if (f == o.options.first()) Modifier.focusRequester(focus) else Modifier
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(f.name + " · " + f.shows.joinToString(", ") { it.title }, color = MaterialTheme.colorScheme.onSurface,
                                    modifier = Modifier.width(360.dp))
                                OutlinedButton(onClick = { c.addFranchiseToChannel(o.channel, f, "franchise") }, modifier = mod) { Text("Order aired") }
                                if (f.hasStoryOrder) OutlinedButton(onClick = { c.addFranchiseToChannel(o.channel, f, "story") }) { Text("Story order") }
                            }
                        }
                    }
                }
                is Overlay.Search -> {
                    var q by remember { mutableStateOf(o.query) }
                    DialogTitle("Add a show")
                    InputField(q, { q = it }, onDone = { c.search(q) }, modifier = Modifier.focusRequester(focus))
                    Row(Modifier.padding(vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Button(onClick = { c.search(q) }) { Text(if (o.busy) "Searching…" else "Search") }
                        OutlinedButton(onClick = { c.close() }) { Text("Done") }
                    }
                    o.error?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(bottom = 8.dp)) }
                    LazyColumn(Modifier.height(380.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(o.results, key = { it.externalId }) { r ->
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Column(Modifier.weight(1f)) {
                                    Text("${r.title}${r.yearStart?.let { " ($it)" } ?: ""}", color = MaterialTheme.colorScheme.onSurface)
                                    Muted(r.network ?: "")
                                }
                                if (r.inLibrary) Muted("Added") else Button(onClick = { c.addShow(r) }) { Text("Add") }
                            }
                        }
                    }
                }
            }
        }
    }
    LaunchedEffect(o) { runCatching { focus.requestFocus() } }
}
