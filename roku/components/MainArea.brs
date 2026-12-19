' Main screens after a profile is chosen: Home, My Shows, My Channels, Schedule.
' Roku can't open other apps (Roku policy), so every "Watch" shows which app, show, season and
' episode to play, and TVShuffle asks "Did you finish?" the next time it opens.

sub initMain()
    m.nav = m.top.findNode("nav")
    m.nav.color = m.brand.text
    m.nav.focusedColor = m.brand.background
    m.nav.observeField("itemSelected", "onNavSelected")
    m.header = m.top.findNode("header")
    m.header.color = m.brand.text
    m.subheader = m.top.findNode("subheader")
    m.subheader.color = m.brand.muted
    m.list = m.top.findNode("list")
    m.list.color = m.brand.text
    m.list.focusedColor = m.brand.background
    m.list.observeField("itemSelected", "onListSelected")
    m.list.observeField("itemFocused", "onListFocused")
    m.list.focusBitmapBlendColor = m.brand.primary
    m.list.focusedColor = m.brand.text
    m.nav.focusBitmapBlendColor = m.brand.primary
    m.nav.focusedColor = m.brand.text
    m.art = m.top.findNode("art")
    m.artFrame = m.top.findNode("artFrame")
    m.artCaption = m.top.findNode("artCaption")
    m.artCaption.color = m.brand.muted
    m.backdrop = m.top.findNode("backdrop")
    m.rows = []
    m.backStack = []
    m.tab = "home"
    m.askedSession = ""
end sub

sub hideMain()
    if m.nav = invalid then return
    m.mainActive = false
    m.nav.visible = false
    m.header.visible = false
    m.subheader.visible = false
    m.list.visible = false
    showArt(invalid, "")
end sub

sub startMain()
    m.mainActive = true
    m.nav.visible = true
    m.header.visible = true
    m.subheader.visible = true
    m.list.visible = true
    content = CreateObject("roSGNode", "ContentNode")
    for each label in ["Home", "My Shows", "My Channels", "YouTube", "Schedule", "Switch profile"]
        content.CreateChild("ContentNode").title = label
    end for
    m.nav.content = content
    reportAddress()
    openTab("home")
end sub

' Tells the PC this Roku's home-network address. Used only if the owner turns on Roku Autopilot, where the PC
' (not this app) opens other apps through Roku's home-network remote control.
sub reportAddress()
    ips = CreateObject("roDeviceInfo").GetIPAddrs()
    for each k in ips
        api("POST", "/devices/me/network", { lan_ip: ips[k] }, "onAddressReported")
        return
    end for
end sub

sub onAddressReported(event as Object)
end sub

' ---------- list helpers ----------
sub setRows(rows as Object)
    m.rows = rows
    content = CreateObject("roSGNode", "ContentNode")
    for each r in rows
        content.CreateChild("ContentNode").title = r.label
    end for
    m.list.content = content
    if rows.Count() > 0 then onListFocusedIndex(0) else showArt(invalid, "")
    if rows.Count() > 0 then
        focusAt = 0
        if m.focusAfter <> invalid then
            if m.focusAfter < rows.Count() then focusAt = m.focusAfter
            m.focusAfter = invalid
        end if
        m.list.jumpToItem = focusAt
        m.list.setFocus(true)
    else
        m.nav.setFocus(true)
    end if
end sub

' ---------- pictures ----------
' Picture and caption for a row: episode still / show art for schedule rows, poster for shows, thumbnails for videos.
function rowArt(r as Object) as Object
    if r = invalid then return { url: invalid, caption: "" }
    if r.image <> invalid then return { url: r.image, caption: "" }
    if r.slot <> invalid then
        it = r.slot.item
        url = it.thumbnail_url
        if url = invalid then url = it.backdrop_url
        if url = invalid then url = it.poster_url
        cap = ""
        if it.title <> invalid then cap = it.title
        return { url: url, caption: cap, backdrop: it.backdrop_url }
    end if
    if r.entry <> invalid then
        url = r.entry.show.backdrop_url
        if url = invalid and r.entry.next_episode <> invalid then url = r.entry.next_episode.image_url
        if url = invalid then url = r.entry.show.poster_url
        cap = ""
        if r.entry.next_episode <> invalid and r.entry.next_episode.title <> invalid then cap = "Next: " + r.entry.next_episode.title
        return { url: url, caption: cap, backdrop: r.entry.show.backdrop_url }
    end if
    if r.video <> invalid then return { url: r.video.thumbnail_url, caption: "" }
    if r.follow <> invalid then return { url: r.follow.channel.thumbnail_url, caption: "" }
    return { url: invalid, caption: "" }
end function

sub showArt(url as Dynamic, caption as String, backdrop = invalid as Dynamic)
    has = url <> invalid and url <> ""
    m.art.visible = has
    m.artFrame.visible = has
    if has then m.art.uri = url
    m.artCaption.text = caption
    m.artCaption.visible = has and caption <> ""
    bd = backdrop
    if bd = invalid then bd = url
    if bd <> invalid and bd <> "" then m.backdrop.uri = bd else m.backdrop.uri = ""
end sub

sub onListFocused()
    onListFocusedIndex(m.list.itemFocused)
end sub

sub onListFocusedIndex(i as Integer)
    if i < 0 or i >= m.rows.Count() then return
    a = rowArt(m.rows[i])
    showArt(a.url, a.caption, a.backdrop)
end sub

sub setHeader(title as String, sub_ as String)
    m.header.text = title
    m.subheader.text = sub_
    m.error.text = ""
end sub

function mainKey(key as String) as Boolean
    if key = "left" and m.list.hasFocus() then
        m.nav.setFocus(true)
        return true
    else if key = "right" and m.nav.hasFocus() and m.rows.Count() > 0 then
        m.list.setFocus(true)
        return true
    else if key = "back" and m.backStack.Count() > 0 then
        prev = m.backStack.Pop()
        openTab(prev)
        return true
    end if
    return false
end function

sub onNavSelected()
    tabs = ["home", "shows", "channels", "youtube", "schedule", "profiles"]
    t = tabs[m.nav.itemSelected]
    m.backStack = []
    if t = "profiles" then
        m.chosen = invalid
        m.reg.Delete("profile_id")
        m.reg.Flush()
        hideMain()
        loadMe()
    else
        openTab(t)
    end if
end sub

sub openTab(t as String)
    m.tab = t
    if t = "home" then
        setHeader("Home", "Loading…")
        api("GET", "/home", invalid, "onHome")
    else if t = "shows" then
        setHeader("My Shows", "Loading…")
        api("GET", "/library", invalid, "onLibrary")
    else if t = "channels" then
        setHeader("My Channels", "Loading…")
        api("GET", "/channels", invalid, "onChannels")
    else if t = "youtube" then
        setHeader("YouTube", "Loading…")
        api("GET", "/youtube/status", invalid, "onYtStatus")
    else if t = "schedule" then
        setHeader("Schedule", "Loading…")
        now = CreateObject("roDateTime")
        later = CreateObject("roDateTime")
        later.FromSeconds(now.AsSeconds() + 2 * 86400)
        api("GET", "/guide?from=" + now.ToISOString() + "&to=" + later.ToISOString(), invalid, "onGuide")
    end if
end sub

function failed(r as Object) as Boolean
    if r.ok then return false
    m.error.text = r.errorMessage
    m.subheader.text = ""
    return true
end function

' ---------- time ----------
function fmtTime(iso as Dynamic) as String
    if iso = invalid then return ""
    dt = CreateObject("roDateTime")
    dt.FromISO8601String(iso)
    dt.ToLocalTime()
    today = CreateObject("roDateTime")
    today.ToLocalTime()
    h = dt.GetHours()
    mins = dt.GetMinutes()
    suffix = "AM"
    if h >= 12 then suffix = "PM"
    h12 = h mod 12
    if h12 = 0 then h12 = 12
    mm = mins.ToStr()
    if mins < 10 then mm = "0" + mm
    if dt.GetDayOfMonth() = today.GetDayOfMonth() and dt.GetMonth() = today.GetMonth() then
        day = "Today"
    else
        day = Left(dt.GetWeekday(), 3)
    end if
    return day + " " + h12.ToStr() + ":" + mm + " " + suffix
end function

function fmt24(hhmm as String) as String
    h = Val(Left(hhmm, 2))
    mm = Right(hhmm, 2)
    suffix = "AM"
    if h >= 12 then suffix = "PM"
    h12 = h mod 12
    if h12 = 0 then h12 = 12
    return h12.ToStr() + ":" + mm + " " + suffix
end function

function epLabel(item as Object) as String
    if item.type = "youtube_video" then return item.show + ": " + item.title
    if item.episode <> invalid then
        return item.show + " S" + item.season.ToStr() + "E" + item.episode.ToStr()
    end if
    return item.show + " S" + item.season.ToStr() + " special"
end function

function briefLabel(ep as Dynamic) as String
    if ep = invalid then return "all caught up"
    prefix = ""
    if ep.show <> invalid then prefix = ep.show + " "
    if ep.episode <> invalid then return prefix + "S" + ep.season.ToStr() + "E" + ep.episode.ToStr()
    return prefix + "S" + ep.season.ToStr() + " special"
end function

function slotRow(s as Object) as Object
    when = fmtTime(s.starts_at)
    if s.anytime = true then when = "Next"
    if s.binge = true then when = "Binge"
    label = when + "  ·  " + epLabel(s.item)
    if s.item.provider_name <> invalid then label = label + "  ·  " + s.item.provider_name
    return { label: label, action: "slot", slot: s }
end function

' ---------- home ----------
sub onHome(event as Object)
    r = event.getData()
    if failed(r) then return
    h = r.data
    rows = []
    if h.now <> invalid then
        setHeader("Now: " + epLabel(h.now.item), h.now.channel + "  ·  " + fmtTime(h.now.starts_at) + "  ·  Select a show to watch or skip it")
        rows.Push(slotRow(h.now))
    else
        setHeader("Home", "Nothing scheduled yet. Add shows in My Shows, then make a channel in My Channels.")
    end if
    for each s in h.up_next
        rows.Push(slotRow(s))
    end for
    setRows(rows)
    if h.pending_confirmation <> invalid and h.pending_confirmation.session_id <> m.askedSession then
        askFinished(h.pending_confirmation)
    end if
end sub

sub askFinished(p as Object)
    m.pending = p
    m.askedSession = p.session_id
    showDialog("Did you finish " + p.title + "?", ["TVShuffle can't see what you watch in other apps, so please tell it."], ["Yes, watched it", "Not finished", "Didn't watch", "Ask later"], "onFinishedAnswer")
end sub

sub onFinishedAnswer()
    i = m.top.dialog.buttonSelected
    closeDialog()
    outcomes = ["completed", "partial", "abandoned"]
    if i < 3 then api("POST", "/playback/sessions/" + m.pending.session_id + "/outcome", { outcome: outcomes[i] }, "onOutcomeSaved")
end sub

sub onOutcomeSaved(event as Object)
    openTab(m.tab)
end sub

' ---------- dialogs ----------
sub showDialog(title as String, message as Object, buttons as Object, callback as String)
    dlg = CreateObject("roSGNode", "StandardMessageDialog")
    dlg.title = title
    dlg.message = message
    dlg.buttons = buttons
    dlg.observeField("buttonSelected", callback)
    m.top.dialog = dlg
end sub

sub closeDialog()
    if m.top.dialog <> invalid then m.top.dialog.close = true
    m.top.dialog = invalid
    m.list.setFocus(true)
end sub

' ---------- list selection ----------
sub onListSelected()
    row = m.rows[m.list.itemSelected]
    if row = invalid then return
    a = row.action
    if a = "slot" then
        m.sel = row.slot
        if row.slot.binge = true then
            showDialog(epLabel(row.slot.item), ["Binge: episodes back to back. Stop to go back to your regular channels; they pick up after the last one you watched."], ["Watch now", "Skip this episode", "Stop binge", "Cancel"], "onSlotAction")
        else
            showDialog(epLabel(row.slot.item), [fmtTime(row.slot.starts_at) + " on " + row.slot.channel], ["Watch now", "Skip this episode", "Cancel"], "onSlotAction")
        end if
    else if a = "addShow" then
        openKeyboard("Search for a show", "", "onSearchKeyboard")
    else if a = "result" then
        m.sel = row.result
        api("POST", "/library", { show_external: { source: "tvmaze", id: row.result.external_id } }, "onShowAdded")
    else if a = "show" then
        m.sel = row.entry
        showDialog(row.entry.show.title, ["Next: " + briefLabel(row.entry.next_episode)], ["Change streaming service", "Remove from My Shows", "Binge this show", "Cancel"], "onShowAction")
    else if a = "provider" then
        api("PATCH", "/library/" + m.sel.id, { preferred_provider: row.slug }, "onProviderSet")
    else if a = "newChannel" then
        openKeyboard("Channel name", "My Evening Channel", "onChannelNameKeyboard")
    else if a = "channel" then
        showChannel(row.channel)
    else if a = "channelAddShow" then
        m.backStack.Push("channels")
        api("GET", "/library", invalid, "onPickShowForChannel")
    else if a = "pickShow" then
        api("POST", "/channels/" + m.channel.id + "/items", { source_id: row.showId }, "onChannelChanged")
    else if a = "channelTime" then
        rows = [{ label: "Anytime (no set time)", action: "setAnytime" }]
        for each t in ["17:00", "17:30", "18:00", "18:30", "19:00", "19:30", "20:00", "20:30", "21:00", "21:30", "22:00", "22:30", "23:00"]
            rows.Push({ label: fmt24(t), action: "setTime", time: t })
        end for
        m.backStack.Push("channels")
        setHeader("Start time for " + m.channel.name, "Anytime plays your lineup whenever you press Watch")
        setRows(rows)
    else if a = "setTime" then
        if m.channel.schedules.Count() > 0 then api("PATCH", "/schedules/" + m.channel.schedules[0].id, { start_time_local: row.time, kind: "nightly" }, "onTimeSet")
    else if a = "setAnytime" then
        if m.channel.schedules.Count() > 0 then api("PATCH", "/schedules/" + m.channel.schedules[0].id, { kind: "anytime" }, "onTimeSet")
    else if a = "channelItem" then
        m.selIndex = row.index
        buttons = ["Move up", "Move down", "Move to top", "Move to bottom", "Remove from channel"]
        st = m.channel.items[row.index].source_type
        if st = "show" or st = "franchise" then buttons.Push("Binge this")
        buttons.Push("Cancel")
        showDialog(row.title, ["Change where this show plays in the lineup. Tonight updates right away."], buttons, "onChannelItemAction")
    else if a = "channelAddFr" then
        m.backStack.Push("channels")
        api("GET", "/franchises", invalid, "onPickFrForChannel")
    else if a = "pickFr" then
        api("POST", "/channels/" + m.channel.id + "/items", { source_type: "franchise", source_id: row.franchiseId, chronology_mode: row.mode }, "onChannelChanged")
    else if a = "channelAddYt" then
        m.backStack.Push("channels")
        api("GET", "/youtube/follows", invalid, "onPickYtForChannel")
    else if a = "pickYt" then
        api("POST", "/channels/" + m.channel.id + "/items", { source_type: "youtube_channel", source_id: row.channelId }, "onChannelChanged")
    else if a = "ytConnect" then
        api("POST", "/youtube/sign-in", {}, "onYtSignIn")
    else if a = "ytSubs" then
        m.backStack.Push("youtube")
        setHeader("Your YouTube subscriptions", "Loading…")
        api("GET", "/youtube/subscriptions", invalid, "onYtSubs")
    else if a = "ytFollow" then
        api("POST", "/youtube/follows", { youtube_id: row.youtubeId }, "onYtFollowed")
    else if a = "ytRefresh" then
        setHeader("YouTube", "Checking for new videos…")
        api("POST", "/youtube/refresh", {}, "onYtChanged")
    else if a = "ytFollowRow" then
        m.sel = row.follow
        showDialog(row.follow.channel.title, [row.follow.queued.ToStr() + " unwatched videos"], ["Remove this channel", "Cancel"], "onYtFollowAction")
    else if a = "ytVideo" then
        m.sel = row.video
        showDialog(row.video.title, ["Roku can't play YouTube inside TVShuffle. Open the YouTube app and search for this title from " + row.video.channel + "."], ["I watched it", "Skip it", "Cancel"], "onYtVideoAction")
    else if a = "ytDisconnect" then
        api("POST", "/youtube/disconnect", {}, "onYtChanged")
    else if a = "deleteChannel" then
        api("DELETE", "/channels/" + m.channel.id, invalid, "onChannelDeleted")
    end if
end sub

' ---------- watching ----------
sub onSlotAction()
    i = m.top.dialog.buttonSelected
    closeDialog()
    if i = 0 then
        api("GET", "/playback/resolve?item_id=" + m.sel.item.id + "&platform=roku", invalid, "onResolved")
    else if i = 1 then
        api("POST", "/slots/" + m.sel.id + "/skip", {}, "onSkipped")
    else if i = 2 and m.sel.binge = true then
        api("DELETE", "/binge", invalid, "onSkipped")
    end if
end sub

' Binge: one show (or franchise) back to back on Home; regular channels pick up where it stops.
sub startBinge(sourceType as String, sourceId as String)
    api("POST", "/binge", { source_type: sourceType, source_id: sourceId }, "onBingeStarted")
end sub

sub onBingeStarted(event as Object)
    if failed(event.getData()) then return
    openTab("home")
end sub

sub onResolved(event as Object)
    r = event.getData()
    if failed(r) then return
    m.plan = r.data
    if r.data.plans.Count() > 0 and r.data.plans[0].type = "open_app" then
        ' Autopilot is on for this Roku: the PC opens the app and moves on when the program ends.
        api("POST", "/playback/remote-launch", { slot_id: m.sel.id }, "onRemoteLaunched")
        return
    end if
    api("POST", "/playback/sessions", { item_id: m.sel.item.id, slot_id: m.sel.id, plan_type: "manual" }, "onSessionStarted")
end sub

sub onSessionStarted(event as Object)
    r = event.getData()
    if failed(r) then return
    text = epLabel(m.sel.item)
    for each p in m.plan.plans
        if p.type = "manual" and p.instructions <> invalid then text = p.instructions.text
    end for
    m.askedSession = r.data.session_id
    showDialog("Watch " + epLabel(m.sel.item), [text, "", "When you come back to TVShuffle, it will ask if you finished."], ["OK"], "onManualOk")
end sub

sub onRemoteLaunched(event as Object)
    r = event.getData()
    if failed(r) then return
    m.askedSession = r.data.session_id
    m.subheader.text = r.data.text
end sub

sub onManualOk()
    closeDialog()
end sub

sub onSkipped(event as Object)
    if failed(event.getData()) then return
    openTab(m.tab)
end sub

' ---------- My Shows ----------
sub onLibrary(event as Object)
    r = event.getData()
    if failed(r) then return
    setHeader("My Shows", "Show data from TVmaze (tvmaze.com), CC BY-SA 4.0")
    rows = [{ label: "+ Add a show", action: "addShow" }]
    for each e in r.data
        label = e.show.title + "  ·  Next: " + briefLabel(e.next_episode)
        if e.preferred_provider <> invalid then label = label + "  ·  " + e.preferred_provider
        rows.Push({ label: label, action: "show", entry: e })
    end for
    setRows(rows)
end sub

sub openKeyboard(title as String, text as String, callback as String)
    dlg = CreateObject("roSGNode", "StandardKeyboardDialog")
    dlg.title = title
    dlg.text = text
    dlg.buttons = ["OK", "Cancel"]
    dlg.observeField("buttonSelected", callback)
    m.top.dialog = dlg
end sub

sub onSearchKeyboard()
    dlg = m.top.dialog
    q = dlg.text
    ok = dlg.buttonSelected = 0
    closeDialog()
    if ok and q.Trim() <> "" then
        setHeader("Searching for " + q + "…", "")
        api("GET", "/catalog/search?q=" + CreateObject("roUrlTransfer").Escape(q), invalid, "onSearchResults")
    end if
end sub

sub onSearchResults(event as Object)
    r = event.getData()
    if failed(r) then return
    m.backStack.Push("shows")
    setHeader("Results", "Select a show to add it. Press Back when you're done.")
    rows = []
    for each c in r.data.results
        label = c.title
        if c.year_start <> invalid then label = label + " (" + c.year_start.ToStr() + ")"
        if c.network <> invalid then label = label + "  ·  " + c.network
        if c.in_library then label = label + "  (added)"
        rows.Push({ label: label, action: "result", result: c })
    end for
    setRows(rows)
end sub

sub onShowAdded(event as Object)
    r = event.getData()
    if failed(r) then return
    m.subheader.text = "Added " + r.data.show.title
end sub

sub onShowAction()
    i = m.top.dialog.buttonSelected
    closeDialog()
    if i = 0 then
        api("GET", "/providers?platform=roku", invalid, "onProviders")
    else if i = 1 then
        api("DELETE", "/library/" + m.sel.id, invalid, "onSkipped")
    else if i = 2 then
        startBinge("show", m.sel.show.id)
    end if
end sub

sub onProviders(event as Object)
    r = event.getData()
    if failed(r) then return
    m.backStack.Push("shows")
    setHeader("Where do you watch " + m.sel.show.title + "?", "")
    rows = []
    for each p in r.data
        rows.Push({ label: p.name, action: "provider", slug: p.slug })
    end for
    setRows(rows)
end sub

sub onProviderSet(event as Object)
    if failed(event.getData()) then return
    m.backStack = []
    openTab("shows")
end sub

' ---------- My Channels ----------
sub onChannels(event as Object)
    r = event.getData()
    if failed(r) then return
    m.channels = r.data
    setHeader("My Channels", "Each channel plays its shows in turn, every night at its start time")
    rows = [{ label: "+ New channel", action: "newChannel" }]
    for each c in r.data
        label = c.name + "  ·  " + c.items.Count().ToStr() + " shows"
        if c.schedules.Count() > 0 then label = label + "  ·  " + fmt24(c.schedules[0].start_time_local)
        rows.Push({ label: label, action: "channel", channel: c })
    end for
    if m.channel <> invalid and m.reopenChannel = true then
        m.reopenChannel = false
        for each c in r.data
            if c.id = m.channel.id then
                showChannel(c)
                return
            end if
        end for
    end if
    setRows(rows)
end sub

sub showChannel(c as Object)
    m.channel = c
    m.backStack = ["channels"]
    when = "No schedule"
    if c.schedules.Count() > 0 then
        if c.schedules[0].kind = "anytime" then
            when = "Anytime (no set time)"
        else
            when = "Every night at " + fmt24(c.schedules[0].start_time_local)
        end if
    end if
    setHeader(c.name, when)
    rows = [{ label: "+ Add a show", action: "channelAddShow" }, { label: "Time: " + when, action: "channelTime" }]
    rows.Push({ label: "+ Add a YouTube channel", action: "channelAddYt" })
    rows.Push({ label: "+ Add a franchise (connected shows)", action: "channelAddFr" })
    m.channelFirstRow = rows.Count()
    for each it in c.items
        nxt = briefLabel(it.next_episode)
        if it.finished then nxt = "finished"
        if it.source_type = "youtube_channel" then
            nxt = "no new videos"
            if it.next_video_title <> invalid then nxt = it.next_video_title
        end if
        n = rows.Count() - m.channelFirstRow + 1
        rows.Push({ label: n.ToStr() + ". " + it.title + "  (next " + nxt + ")", action: "channelItem", index: n - 1, title: it.title, image: it.image_url })
    end for
    rows.Push({ label: "Delete this channel", action: "deleteChannel" })
    setRows(rows)
end sub

sub onChannelNameKeyboard()
    dlg = m.top.dialog
    name = dlg.text
    ok = dlg.buttonSelected = 0
    closeDialog()
    if ok then
        if name.Trim() = "" then name = "My Channel"
        api("POST", "/channels", { name: name, schedule: { kind: "anytime", start_time_local: "20:00" } }, "onChannelCreated")
    end if
end sub

sub onChannelCreated(event as Object)
    r = event.getData()
    if failed(r) then return
    showChannel(r.data)
end sub

sub onPickShowForChannel(event as Object)
    r = event.getData()
    if failed(r) then return
    inChannel = {}
    for each it in m.channel.items
        inChannel[it.source_id] = true
    end for
    rows = []
    for each e in r.data
        if not inChannel.DoesExist(e.show.id) then rows.Push({ label: e.show.title, action: "pickShow", showId: e.show.id })
    end for
    if rows.Count() = 0 then
        setHeader("Add a show to " + m.channel.name, "All your shows are already here. Add more in My Shows.")
    else
        setHeader("Add a show to " + m.channel.name, "")
    end if
    setRows(rows)
end sub

sub onChannelItemAction()
    i = m.top.dialog.buttonSelected
    closeDialog()
    ids = []
    for each it in m.channel.items
        ids.Push(it.id)
    end for
    k = m.selIndex
    last = ids.Count() - 1
    if i = 4 then
        api("DELETE", "/channels/" + m.channel.id + "/items/" + ids[k], invalid, "onChannelChanged")
        return
    end if
    st = m.channel.items[k].source_type
    if i = 5 and (st = "show" or st = "franchise") then
        startBinge(st, m.channel.items[k].source_id)
        return
    end if
    target = k
    if i = 0 then target = k - 1
    if i = 1 then target = k + 1
    if i = 2 then target = 0
    if i = 3 then target = last
    if i > 3 or target < 0 or target > last or target = k then return
    moved = ids[k]
    ids.Delete(k)
    out = []
    for j = 0 to last - 1
        if j = target then out.Push(moved)
        out.Push(ids[j])
    end for
    if target = last then out.Push(moved)
    m.focusAfter = m.channelFirstRow + target  ' keep the moved show selected, so OK moves it again
    api("PUT", "/channels/" + m.channel.id + "/items/order", { item_ids: out }, "onChannelChanged")
end sub

sub onChannelChanged(event as Object)
    r = event.getData()
    if failed(r) then return
    showChannel(r.data)
end sub

sub onTimeSet(event as Object)
    if failed(event.getData()) then return
    m.reopenChannel = true
    api("GET", "/channels", invalid, "onChannels")
end sub

sub onChannelDeleted(event as Object)
    if failed(event.getData()) then return
    m.channel = invalid
    m.backStack = []
    openTab("channels")
end sub

' ---------- Schedule ----------
sub onGuide(event as Object)
    r = event.getData()
    if failed(r) then return
    setHeader("Schedule", "The next two days")
    rows = []
    for each s in r.data.slots
        row = slotRow(s)
        row.label = row.label + "  ·  " + s.channel
        if s.state <> "planned" then row.label = row.label + "  (" + s.state + ")"
        rows.Push(row)
    end for
    setRows(rows)
end sub


' ---------- YouTube ----------
' Roku can't play YouTube inside another app and can't open the YouTube app (Roku policy), so on Roku
' this screen manages channels and the queue; playback happens on Android TV or in the YouTube app.
sub onYtStatus(event as Object)
    r = event.getData()
    if failed(r) then return
    st = r.data
    if not st.configured then
        setHeader("YouTube", "Not set up yet. On your PC, open the TVShuffle admin page and add the Google client.")
        setRows([])
    else if not st.connected then
        setHeader("YouTube", "Connect your YouTube account to choose channels from your subscriptions.")
        setRows([{ label: "Connect YouTube", action: "ytConnect" }])
    else
        m.ytNote = st.quota_note
        api("GET", "/youtube/follows", invalid, "onYtFollows")
    end if
end sub

sub onYtFollows(event as Object)
    r = event.getData()
    if failed(r) then return
    m.ytFollows = r.data
    api("GET", "/youtube/queue?limit=30", invalid, "onYtQueue")
end sub

sub onYtQueue(event as Object)
    r = event.getData()
    if failed(r) then return
    setHeader("YouTube", "Select a video to mark it watched or skip it. Watch videos in the YouTube app or on Android TV.")
    rows = [{ label: "+ Add channels from my subscriptions", action: "ytSubs" }, { label: "Check for new videos", action: "ytRefresh" }]
    for each f in m.ytFollows
        rows.Push({ label: "Channel: " + f.channel.title + "  (" + f.queued.ToStr() + " unwatched)", action: "ytFollowRow", follow: f })
    end for
    for each v in r.data
        rows.Push({ label: v.title + "  ·  " + v.channel, action: "ytVideo", video: v })
    end for
    rows.Push({ label: "Disconnect YouTube", action: "ytDisconnect" })
    setRows(rows)
end sub

sub onYtSignIn(event as Object)
    r = event.getData()
    if failed(r) then return
    showDialog("Connect YouTube", ["On your phone or computer, go to " + r.data.verification_url, "and enter this code:", r.data.user_code, "", "This screen closes by itself when you're done."], ["Cancel"], "onYtSignInCancel")
    m.ytTimer = CreateObject("roSGNode", "Timer")
    m.ytTimer.duration = r.data.interval
    m.ytTimer.repeat = true
    m.ytTimer.observeField("fire", "onYtPollTimer")
    m.ytTimer.control = "start"
end sub

sub onYtPollTimer()
    api("POST", "/youtube/sign-in/poll", {}, "onYtPoll")
end sub

sub stopYtTimer()
    if m.ytTimer <> invalid then m.ytTimer.control = "stop"
    m.ytTimer = invalid
end sub

sub onYtSignInCancel()
    stopYtTimer()
    closeDialog()
end sub

sub onYtPoll(event as Object)
    r = event.getData()
    if not r.ok or m.ytTimer = invalid then return
    st = r.data.status
    if st = "pending" then return
    stopYtTimer()
    closeDialog()
    if st = "connected" then
        openTab("youtube")
    else
        showDialog("YouTube", ["Sign-in didn't finish. Choose Connect YouTube to try again."], ["OK"], "onManualOk")
    end if
end sub

sub onYtSubs(event as Object)
    r = event.getData()
    if failed(r) then return
    setHeader("Your YouTube subscriptions", "Select a channel to add it to TVShuffle")
    rows = []
    for each c in r.data
        label = c.title
        if c.followed then label = label + "  (added)"
        rows.Push({ label: label, action: "ytFollow", youtubeId: c.youtube_id })
    end for
    setRows(rows)
end sub

sub onYtFollowed(event as Object)
    if failed(event.getData()) then return
    m.subheader.text = "Added " + event.getData().data.channel.title
end sub

sub onYtChanged(event as Object)
    if failed(event.getData()) then return
    openTab("youtube")
end sub

sub onYtFollowAction()
    i = m.top.dialog.buttonSelected
    closeDialog()
    if i = 0 then api("DELETE", "/youtube/follows/" + m.sel.id, invalid, "onYtChanged")
end sub

sub onYtVideoAction()
    i = m.top.dialog.buttonSelected
    closeDialog()
    statuses = ["completed", "skipped"]
    if i < 2 then api("POST", "/youtube/videos/" + m.sel.id + "/progress", { status: statuses[i] }, "onYtChanged")
end sub

sub onPickFrForChannel(event as Object)
    r = event.getData()
    if failed(r) then return
    inChannel = {}
    for each it in m.channel.items
        inChannel[it.source_id] = true
    end for
    rows = []
    for each f in r.data
        if not inChannel.DoesExist(f.id) then
            rows.Push({ label: f.name + " (in the order they aired)", action: "pickFr", franchiseId: f.id, mode: "franchise" })
            if f.has_story_order then rows.Push({ label: f.name + " (story order)", action: "pickFr", franchiseId: f.id, mode: "story" })
        end if
    end for
    if rows.Count() = 0 then
        setHeader("Add a franchise", "No franchises to add. Make one on your PC: admin page, Franchises.")
    else
        setHeader("Add a franchise to " + m.channel.name, "Crossover episodes always play together")
    end if
    setRows(rows)
end sub

sub onPickYtForChannel(event as Object)
    r = event.getData()
    if failed(r) then return
    inChannel = {}
    for each it in m.channel.items
        inChannel[it.source_id] = true
    end for
    rows = []
    for each f in r.data
        if not inChannel.DoesExist(f.channel.id) then rows.Push({ label: f.channel.title, action: "pickYt", channelId: f.channel.id })
    end for
    if rows.Count() = 0 then
        setHeader("Add a YouTube channel", "No YouTube channels to add. Add some on the YouTube screen first.")
    else
        setHeader("Add a YouTube channel to " + m.channel.name, "")
    end if
    setRows(rows)
end sub
