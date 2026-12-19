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
            androidx.compose.foundation.Image(
                androidx.compose.ui.res.painterResource(com.tvshuffle.tv.R.drawable.mark),
                contentDescription = androidx.compose.ui.res.stringResource(com.tvshuffle.tv.R.string.brand_name),
                modifier = Modifier.height(34.dp),
            )
            Spacer(Modifier.width(18.dp))
            Tab.entries.forEachIndexed { i, t ->
                val mod = if (i == 0) Modifier.focusRequester(first) else Modifier
                TvButton(t.label, { c.select(t) }, mod.padding(end = 6.dp), primary = c.tab == t, width = 122.dp)
            }
            Spacer(Modifier.weight(1f))
            TvButton(profileName, onSwitchProfile, width = 120.dp)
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

private fun slotWhen(c: MainController, slot: Slot): String =
    if (slot.binge) "Binge · ${slot.item.show}"
    else (if (slot.anytime) "Next" else formatTime(slot.startsAt, c.timezone)) + " · ${slot.channel}"

/** Small card: picture on top, details and two buttons below. */
@Composable
private fun SlotCard(c: MainController, slot: Slot) {
    val context = LocalContext.current
    Column(Modifier.width(380.dp).background(MaterialTheme.colorScheme.surface, RoundedCornerShape(14.dp))) {
        Art(slot.item.wideArt, Modifier.fillMaxWidth().height(214.dp), corner = 14.dp)
        Column(Modifier.padding(16.dp)) {
            Text(slotWhen(c, slot).uppercase(), color = MaterialTheme.colorScheme.secondary,
                style = MaterialTheme.typography.labelMedium, maxLines = 1)
            Text(slot.item.label(), style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface,
                fontWeight = FontWeight.Bold, maxLines = 1)
            Text(slot.item.title ?: " ", color = MaterialTheme.colorScheme.onSurface, maxLines = 1)
            Muted(slot.item.providerName?.let { "On $it" } ?: "No service chosen")
            Spacer(Modifier.height(12.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                TvButton("Watch", { c.watch(context, slot) }, primary = true, width = ButtonWidth.Small)
                TvButton("Skip", { c.skip(slot) }, width = ButtonWidth.Small)
            }
        }
    }
}

/** The big "Now" banner: the show's art across the screen, details on a dark fade at the left. */
@Composable
private fun HeroCard(c: MainController, slot: Slot) {
    val context = LocalContext.current
    val bg = MaterialTheme.colorScheme.background
    Box(Modifier.fillMaxWidth().height(340.dp)) {
        Art(slot.item.backdropUrl ?: slot.item.wideArt, Modifier.fillMaxSize(), corner = 18.dp)
        Box(Modifier.fillMaxSize().background(scrimLeft(bg), RoundedCornerShape(18.dp)))
        Column(Modifier.padding(32.dp).width(620.dp).align(Alignment.CenterStart)) {
            Text("NOW · " + slotWhen(c, slot).uppercase(), color = MaterialTheme.colorScheme.secondary,
                style = MaterialTheme.typography.labelLarge, maxLines = 1)
            Text(slot.item.label(), style = MaterialTheme.typography.displaySmall, color = MaterialTheme.colorScheme.onBackground,
                fontWeight = FontWeight.Black, maxLines = 2)
            slot.item.title?.let { Text(it, style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onBackground, maxLines = 1) }
            Muted(slot.item.providerName?.let { "On $it" } ?: "No service chosen")
            Spacer(Modifier.height(18.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                TvButton("▶  Watch", { c.watch(context, slot) }, primary = true, width = ButtonWidth.Medium)
                TvButton("Skip", { c.skip(slot) }, width = ButtonWidth.Medium)
                if (slot.binge) TvButton("Stop binge", { c.stopBinge() }, width = ButtonWidth.Medium)
            }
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
            Spacer(Modifier.height(16.dp))
            if (h?.now != null) HeroCard(c, h.now)
            else {
                Heading("Now")
                Muted("Nothing scheduled yet. Add shows in My Shows, then make a channel in My Channels.")
            }
        }
        if (!h?.upNext.isNullOrEmpty()) item {
            Heading("Up next")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(16.dp)) { items(h!!.upNext, key = { it.id }) { SlotCard(c, it) } }
        }
        if (!h?.channels.isNullOrEmpty()) item {
            Heading("Your channels")
            LazyRow(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                items(h!!.channels, key = { it.id }) { ch ->
                    Card(onClick = { c.select(Tab.Channels) }, modifier = Modifier.size(280.dp, 110.dp)) {
                        Column(Modifier.fillMaxSize().background(
                            androidx.compose.ui.graphics.Brush.linearGradient(listOf(MaterialTheme.colorScheme.surface, androidx.compose.ui.graphics.Color(0xFF3A1019)))
                        ).padding(16.dp)) {
                            Text(ch.name, style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold, maxLines = 1)
                            Text(ch.nextStart?.let { "Next: " + formatTime(it, c.timezone) } ?: "Nothing scheduled",
                                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
                        }
                    }
                }
            }
        }
        item { Spacer(Modifier.height(24.dp)) }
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
                TvButton("Add a show", { c.openSearch() }, primary = true)
            }
            if (c.library.isEmpty()) Muted("No shows yet. Choose \"Add a show\" to search.")
        }
        items(c.library, key = { it.id }) { e -> ShowRow(c, e) }
        item { Muted("Show data and pictures from TVmaze (tvmaze.com), CC BY-SA 4.0", Modifier.padding(top = 16.dp)) }
    }
}

@Composable
private fun ShowRow(c: MainController, e: LibraryEntry) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Art(e.show.posterUrl, Modifier.size(60.dp, 88.dp), corner = 8.dp)
        Spacer(Modifier.width(16.dp))
        Column(Modifier.weight(1f)) {
            Text(e.show.title, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Bold)
            Muted(
                (e.nextEpisode?.let { "Next: ${it.label()}" + (it.title?.let { t -> " · $t" } ?: "") } ?: "All caught up") +
                    " · ${e.watchedCount}/${e.show.episodeCount} watched"
            )
        }
        TvButton("Binge", { c.binge("show", e.show.id) }, width = ButtonWidth.Small)
        Spacer(Modifier.width(10.dp))
        TvButton(e.preferredProvider?.let { providerLabel(it) } ?: "Choose service", { c.pickProvider(e) }, width = ButtonWidth.Medium)
        Spacer(Modifier.width(10.dp))
        TvButton("Remove", { c.removeShow(e) }, width = ButtonWidth.Small)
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
                TvButton("New channel", { c.overlay = Overlay.NewChannel }, primary = true)
            }
            if (c.channels.isEmpty()) Muted("Make a channel, add a few shows, and TVShuffle plans your nights.")
        }
        items(c.channels, key = { it.id }) { ch -> ChannelBlock(c, ch) }
    }
}

@Composable
private fun ChannelBlock(c: MainController, ch: Channel) {
    Column(Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(18.dp)) {
        val sched = ch.schedules.firstOrNull()
        Text(ch.name, style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Bold)
        Muted(sched?.let {
            (if (it.kind == "anytime") "Anytime (no set time)" else "Every night at ${format24(it.startTimeLocal)}") +
                if (it.pausedFrom != null) " (paused)" else ""
        } ?: "No schedule")
        if (ch.items.size > 1) Muted("Use ▲ and ▼ to change the order. Tonight's lineup updates right away.")
        ch.items.forEachIndexed { i, item ->
          key(item.id) {
            Row(Modifier.padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                TvButton("▲", { c.moveInChannel(ch, i, -1) }, width = ButtonWidth.Square)
                Spacer(Modifier.width(6.dp))
                TvButton("▼", { c.moveInChannel(ch, i, +1) }, width = ButtonWidth.Square)
                Spacer(Modifier.width(14.dp))
                Art(item.imageUrl, Modifier.size(40.dp, 58.dp), corner = 6.dp)
                Spacer(Modifier.width(12.dp))
                Text("${i + 1}. ${item.title}", color = MaterialTheme.colorScheme.onSurface, maxLines = 1, modifier = Modifier.width(240.dp))
                val next = if (item.sourceType == "youtube_channel") {
                    item.nextVideoTitle?.let { "Next: $it" } ?: "No new videos"
                } else if (item.finished) "Finished" else item.nextEpisode?.let { "Next: ${it.label()}" } ?: ""
                Muted(next, Modifier.weight(1f).padding(end = 10.dp))
                if (item.sourceType == "show" || item.sourceType == "franchise") {
                    TvButton("Binge", { c.binge(item.sourceType, item.sourceId) }, width = ButtonWidth.Small)
                    Spacer(Modifier.width(8.dp))
                }
                TvButton("Remove", { c.removeFromChannel(ch, item.id) }, width = ButtonWidth.Small)
            }
          }
        }
        val context = LocalContext.current
        Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            TvButton("▶  Play channel", { c.playChannel(context, ch) }, primary = true)
            TvButton("Add show", { c.pickShow(ch) })
            TvButton("Add YouTube", { c.pickYouTube(ch) })
            TvButton("Add franchise", { c.pickFranchise(ch) })
        }
        Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            TvButton("Time", { c.overlay = Overlay.PickTime(ch) })
            TvButton("Delete channel", { c.deleteChannel(ch) })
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
                Row(Modifier.padding(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Art(s.item.wideArt, Modifier.size(96.dp, 54.dp), corner = 6.dp)
                    Spacer(Modifier.width(16.dp))
                    Text(if (s.anytime) "In line" else formatTime(s.startsAt, c.timezone), modifier = Modifier.width(200.dp))
                    Text(s.channel, modifier = Modifier.width(220.dp), maxLines = 1)
                    Text(s.item.label() + (s.item.title?.let { " · $it" } ?: ""), modifier = Modifier.weight(1f), maxLines = 1)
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
                    TvButton("Connect YouTube", { c.connectYouTube() }, Modifier.padding(top = 10.dp), primary = true, width = ButtonWidth.Large)
                }
            }
            else -> {
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        val ctx = LocalContext.current
                        TvButton("▶  Play all", { c.playQueue(ctx) }, primary = true, width = 145.dp)
                        TvButton(if (c.youtubeInApp) "Plays in: TVShuffle" else "Plays in: YouTube", { c.toggleYouTubePlayer() }, width = 210.dp)
                        TvButton("Add channels", { c.openSubscriptions() }, width = 145.dp)
                        TvButton("Check for new", { c.checkNewVideos() }, width = 145.dp)
                        TvButton("Disconnect", { c.disconnectYouTube() }, width = 145.dp)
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
        Art(f.channel.thumbnailUrl, Modifier.size(56.dp, 56.dp), corner = 28.dp)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(f.channel.title, color = MaterialTheme.colorScheme.onSurface)
            Muted("${f.queued} unwatched")
        }
        TvButton(if (f.excludeShorts) "Shorts: off" else "Shorts: on", { c.toggleShorts(f) }, width = ButtonWidth.Medium)
        Spacer(Modifier.width(10.dp))
        TvButton("Remove", { c.unfollow(f) }, width = ButtonWidth.Small)
    }
}

private fun duration(sec: Int?): String = sec?.let { "%d:%02d".format(it / 60, it % 60) } ?: ""

@Composable
private fun VideoRow(c: MainController, v: YouTubeVideo, index: Int) {
    Row(
        Modifier.fillMaxWidth().background(MaterialTheme.colorScheme.surface, RoundedCornerShape(12.dp)).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Art(v.thumbnailUrl, Modifier.size(128.dp, 72.dp), corner = 8.dp)
        Spacer(Modifier.width(14.dp))
        Column(Modifier.weight(1f)) {
            Text(v.title, color = MaterialTheme.colorScheme.onSurface, maxLines = 2)
            Muted("${v.channel} · ${duration(v.durationSeconds)}" + if (v.status == "started" || v.status == "in_progress") " · started" else "")
        }
        val ctx = LocalContext.current
        TvButton("Play", { c.playQueue(ctx, index) }, primary = true, width = ButtonWidth.Small)
        Spacer(Modifier.width(10.dp))
        TvButton("Skip", { c.skipVideo(v) }, width = ButtonWidth.Small)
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
