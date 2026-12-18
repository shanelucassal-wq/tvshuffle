' Phase 1 shell: connect to the backend, pair, pick a profile, show a placeholder home.
' Programming logic lives on the backend; this app only renders and reports.

sub init()
    m.brand = Branding()
    m.top.backgroundColor = m.brand.background
    m.top.findNode("bg").color = m.brand.background
    m.name = m.top.findNode("brandName")
    m.name.text = m.brand.name
    m.name.color = m.brand.text
    tag = m.top.findNode("brandTagline")
    tag.text = m.brand.tagline
    tag.color = m.brand.accent
    m.title = m.top.findNode("title")
    m.title.color = m.brand.text
    m.body = m.top.findNode("body")
    m.body.color = m.brand.muted
    m.code = m.top.findNode("code")
    m.code.color = m.brand.accent
    m.menu = m.top.findNode("menu")
    m.menu.color = m.brand.text
    m.menu.focusedColor = m.brand.background
    m.menu.observeField("itemSelected", "onMenuSelected")
    m.error = m.top.findNode("error")
    m.pollTimer = m.top.findNode("pollTimer")
    m.pollTimer.observeField("fire", "onPollTimer")

    m.reg = CreateObject("roRegistrySection", "tvshuffle")
    m.server = m.reg.Read("server_url")
    m.token = m.reg.Read("device_token")
    m.menuActions = []
    m.tasks = {}
    m.mainActive = false
    initMain()

    if m.server = "" then
        showServerSetup("")
    else if m.token = "" then
        startPairing()
    else
        loadMe()
    end if
end sub

' ---------- helpers ----------
sub setScreen(title as String, body as String)
    hideMain()
    m.title.visible = true
    m.body.visible = true
    m.title.text = title
    m.body.text = body
    m.error.text = ""
    m.code.visible = false
    m.menu.visible = false
end sub

sub showMenu(labels as Object, actions as Object)
    content = CreateObject("roSGNode", "ContentNode")
    for each label in labels
        item = content.CreateChild("ContentNode")
        item.title = label
    end for
    m.menuActions = actions
    m.menu.content = content
    m.menu.visible = true
    m.menu.jumpToItem = 0
    m.menu.setFocus(true)
end sub

sub api(method as String, path as String, body as Dynamic, callback as String, extraHeaders = invalid as Dynamic)
    headers = {}
    if m.token <> "" then headers["Authorization"] = "Bearer " + m.token
    if m.chosen <> invalid then headers["X-Profile-Id"] = m.chosen.id
    if extraHeaders <> invalid then headers.Append(extraHeaders)
    task = CreateObject("roSGNode", "ApiTask")
    task.request = { method: method, url: m.server + "/v1" + path, body: body, headers: headers }
    task.observeField("response", callback)
    task.control = "RUN"
    m.tasks[callback] = task ' keep a reference until it completes
end sub

function normalizeServer(input as String) as String
    url = input.Trim()
    while Right(url, 1) = "/"
        url = Left(url, Len(url) - 1)
    end while
    if LCase(Left(url, 7)) <> "http://" and LCase(Left(url, 8)) <> "https://" then url = "http://" + url
    hostPart = Mid(url, Instr(1, url, "://") + 3)
    if Instr(1, hostPart, ":") = 0 then url = url + ":8000"
    return url
end function

' ---------- server setup ----------
sub showServerSetup(errorText as String)
    m.pollTimer.control = "stop"
    setScreen("Connect to your " + m.brand.name + " server", "Enter the address shown when you start the server on your PC, for example 192.168.1.100:8000.")
    m.error.text = errorText
    showMenu(["Enter server address"], ["enterServer"])
end sub

sub openServerKeyboard()
    dlg = CreateObject("roSGNode", "StandardKeyboardDialog")
    dlg.title = "Server address"
    dlg.buttons = ["Connect", "Cancel"]
    if m.server <> "" then dlg.text = m.server else dlg.text = "192.168.1."
    dlg.observeField("buttonSelected", "onServerDialog")
    m.top.dialog = dlg
end sub

sub onServerDialog()
    dlg = m.top.dialog
    if dlg.buttonSelected = 0 then
        m.pendingServer = normalizeServer(dlg.text)
        m.top.dialog = invalid
        m.server = m.pendingServer
        setScreen("Connecting…", m.server)
        api("GET", "/branding", invalid, "onBrandingChecked")
    else
        m.top.dialog = invalid
        m.menu.setFocus(true)
    end if
end sub

sub onBrandingChecked(event as Object)
    r = event.getData()
    if r.ok then
        m.reg.Write("server_url", m.server)
        m.reg.Flush()
        startPairing()
    else
        showServerSetup("Can't reach " + m.server + ". Check the address and that the server is running.")
    end if
end sub

' ---------- pairing ----------
sub startPairing()
    m.token = ""
    info = CreateObject("roDeviceInfo")
    body = { platform: "roku", model: info.GetModelDisplayName(), os_version: "Roku OS " + info.GetOSVersion().major + "." + info.GetOSVersion().minor, app_version: "0.2.0" }
    setScreen("Pair this TV", "Requesting a code…")
    api("POST", "/devices/pair/start", body, "onPairStarted")
end sub

sub onPairStarted(event as Object)
    r = event.getData()
    if not r.ok then
        showServerSetup("Pairing failed: " + r.errorMessage)
        return
    end if
    m.pairing = r.data
    setScreen("Pair this TV", "On your phone or computer, open " + m.server + "/admin and enter this code:")
    m.code.text = Left(m.pairing.code, 3) + " " + Mid(m.pairing.code, 4)
    m.code.visible = true
    showMenu(["Change server"], ["changeServer"])
    m.pollTimer.duration = m.pairing.poll_interval_s
    m.pollTimer.control = "start"
end sub

sub onPollTimer()
    api("GET", "/devices/pair/" + m.pairing.pairing_id, invalid, "onPollResult", { "X-Poll-Secret": m.pairing.poll_secret })
end sub

sub onPollResult(event as Object)
    r = event.getData()
    if not r.ok or r.data = invalid then return ' transient; keep polling
    status = r.data.status
    if status = "approved" then
        m.pollTimer.control = "stop"
        m.token = r.data.device_token
        m.reg.Write("device_token", m.token)
        m.reg.Flush()
        loadMe()
    else if status = "expired" or status = "consumed" then
        m.pollTimer.control = "stop"
        startPairing()
    end if
end sub

' ---------- profiles ----------
sub loadMe()
    setScreen("Loading…", "")
    api("GET", "/me", invalid, "onMe")
end sub

sub onMe(event as Object)
    r = event.getData()
    if r.ok then
        m.me = r.data
        last = m.reg.Read("profile_id")
        for each p in m.me.profiles
            if p.id = last and not p.has_pin then
                m.chosen = p
                showHome()
                return
            end if
        end for
        showProfiles()
    else if r.status = 401 then
        m.reg.Delete("device_token")
        m.reg.Flush()
        startPairing()
    else
        showServerSetup(r.errorMessage)
    end if
end sub

sub showProfiles()
    setScreen("Who's watching?", "")
    labels = []
    actions = []
    for each p in m.me.profiles
        label = p.name
        if p.has_pin then label = label + "  (PIN)"
        if p.is_kids then label = label + "  · Kids"
        labels.Push(label)
        actions.Push({ action: "profile", profile: p })
    end for
    showMenu(labels, actions)
end sub

sub chooseProfile(p as Object)
    m.chosen = p
    if p.has_pin then
        dlg = CreateObject("roSGNode", "StandardPinPadDialog")
        dlg.title = "Enter PIN for " + p.name
        dlg.buttons = ["OK", "Cancel"]
        dlg.observeField("buttonSelected", "onPinDialog")
        m.top.dialog = dlg
    else
        showHome()
    end if
end sub

sub onPinDialog()
    dlg = m.top.dialog
    pin = dlg.pin
    m.top.dialog = invalid
    if dlg.buttonSelected = 0 then
        api("POST", "/profiles/" + m.chosen.id + "/unlock", { pin: pin }, "onUnlock")
    else
        m.menu.setFocus(true)
    end if
end sub

sub onUnlock(event as Object)
    r = event.getData()
    if r.ok then
        showHome()
    else
        showProfiles()
        if r.errorCode = "wrong_pin" then m.error.text = "Incorrect PIN" else m.error.text = r.errorMessage
    end if
end sub

' ---------- home ----------
sub showHome()
    m.reg.Write("profile_id", m.chosen.id)
    m.reg.Flush()
    setScreen("", "")
    m.title.visible = false
    m.body.visible = false
    startMain()
end sub

' ---------- input ----------
sub onMenuSelected()
    action = m.menuActions[m.menu.itemSelected]
    if type(action) = "roAssociativeArray" then
        if action.action = "profile" then chooseProfile(action.profile)
    else if action = "enterServer" then
        openServerKeyboard()
    else if action = "changeServer" then
        showServerSetup("")
    else if action = "switchProfile" then
        showProfiles()
    end if
end sub

function onKeyEvent(key as String, press as Boolean) as Boolean
    if not press then return false
    if m.mainActive = true then return mainKey(key)
    return false
end function
