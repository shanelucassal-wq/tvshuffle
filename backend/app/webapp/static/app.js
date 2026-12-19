// TVShuffle phone app: everything goes through the server's /v1 API, signed in as the owner (cookie).
"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const S = { profile: localStorage.getItem("tvs_profile"), profiles: [], tab: "home", tz: "America/New_York", providers: [] };

async function api(method, path, body) {
  const headers = { "X-TVS-Web": "1" };
  if (S.profile) headers["X-Profile-Id"] = S.profile;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const r = await fetch(path.startsWith("/app") ? path : "/v1" + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), credentials: "same-origin" });
  if (r.status === 401) { showLogin(); throw new Error("Sign in first"); }
  if (r.status === 204) return null;
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new Error((data && data.error && data.error.message) || (data && data.detail && JSON.stringify(data.detail)) || ("Error " + r.status));
  return data;
}

function toast(msg) { const t = $("#toast"); t.textContent = msg; t.style.display = "block"; clearTimeout(t._h); t._h = setTimeout(() => (t.style.display = "none"), 2600); }
async function run(fn, okMsg) { try { await fn(); if (okMsg) toast(okMsg); } catch (e) { if (e.message !== "Sign in first") toast(e.message); } }
function sheet(html) { $("#sheetBody").innerHTML = html; $("#sheet").style.display = "flex"; }
function closeSheet() { $("#sheet").style.display = "none"; }
$("#sheet").addEventListener("click", (e) => { if (e.target.id === "sheet") closeSheet(); });

function fmtTime(iso) {
  const d = new Date(iso);
  const day = d.toLocaleDateString(undefined, { weekday: "short", timeZone: S.tz });
  const today = new Date().toLocaleDateString(undefined, { weekday: "short", timeZone: S.tz });
  return (day === today ? "" : day + " ") + d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", timeZone: S.tz });
}
function fmt24(hhmm) { const [h, m] = hhmm.split(":").map(Number); return ((h + 11) % 12 + 1) + ":" + String(m).padStart(2, "0") + (h < 12 ? " AM" : " PM"); }
const epLabel = (it) => it.type === "youtube_video" ? it.show + " (YouTube)" : it.show + (it.episode != null ? ` S${it.season}E${it.episode}` : ` S${it.season} special`);
const briefLabel = (e) => e ? (e.show ? e.show + " " : "") + (e.episode != null ? `S${e.season}E${e.episode}` : `S${e.season} special`) : "All caught up";
const art = (it) => it.thumbnail_url || it.backdrop_url || it.poster_url || "";
const bg = (url) => url ? `style="background-image:url('${esc(url)}')"` : "";

// ---------- sign in / profile ----------
function showLogin(err) {
  $("#nav").hidden = true; $("#profileBtn").hidden = true;
  $("#main").innerHTML = `<div class="login"><h2>Sign in</h2><p class="muted">Use the email and password from your TVShuffle admin page.</p>
    <form id="lf"><label>Email</label><input name="email" type="email" autocomplete="username" required>
    <label>Password</label><input name="password" type="password" autocomplete="current-password" required>
    <button class="primary" style="width:100%;margin-top:16px">Sign in</button><div class="err">${esc(err || "")}</div></form></div>`;
  $("#lf").onsubmit = async (e) => {
    e.preventDefault();
    const r = await fetch("/app/login", { method: "POST", body: new URLSearchParams(new FormData(e.target)), credentials: "same-origin" });
    const d = await r.json().catch(() => ({}));
    if (d.ok) start(); else showLogin(d.error || "Sign-in failed");
  };
}

async function start() {
  try { S.profiles = await api("GET", "/profiles"); } catch (e) { return; }
  if (!S.profiles.find((p) => p.id === S.profile)) S.profile = S.profiles.length === 1 ? S.profiles[0].id : null;
  if (!S.profile) return pickProfile();
  localStorage.setItem("tvs_profile", S.profile);
  const p = S.profiles.find((x) => x.id === S.profile);
  S.tz = p.timezone || S.tz;
  $("#profileBtn").textContent = p.name; $("#profileBtn").hidden = S.profiles.length < 2;
  $("#nav").hidden = false;
  api("GET", "/providers").then((x) => (S.providers = x)).catch(() => {});
  go(S.tab);
}
function pickProfile() {
  $("#nav").hidden = true;
  $("#main").innerHTML = `<h2>Who's watching?</h2><div class="list">` +
    S.profiles.map((p) => `<button data-p="${p.id}">${esc(p.name)}</button>`).join("") + `</div>`;
  document.querySelectorAll("[data-p]").forEach((b) => (b.onclick = () => { S.profile = b.dataset.p; start(); }));
}
$("#profileBtn").onclick = () => { S.profile = null; localStorage.removeItem("tvs_profile"); pickProfile(); };

document.querySelectorAll("#nav button").forEach((b) => (b.onclick = () => go(b.dataset.tab)));
function go(tab) {
  S.tab = tab;
  document.querySelectorAll("#nav button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  ({ home: Home, shows: Shows, channels: Channels, schedule: Schedule, more: More })[tab]();
  window.scrollTo(0, 0);
}
const refresh = () => go(S.tab);

// ---------- watching ----------
async function slotActions(slot) {
  let rokus = [];
  try { rokus = (await api("GET", "/app/rokus")).rokus.filter((r) => r.ready); } catch (e) {}
  const roku = rokus.map((r) => `<button class="primary" data-roku="${r.id}">▶ Play on ${esc(r.name)}</button>`).join("");
  sheet(`<div class="gold">${esc(slot.channel)}</div><h3 style="margin:6px 0">${esc(epLabel(slot.item))}</h3>
    <div class="muted">${esc(slot.item.title || "")}${slot.item.provider_name ? " · on " + esc(slot.item.provider_name) : ""}</div>
    <div class="list" style="margin-top:14px">${roku || `<p class="muted">To start it from your phone, turn on Roku Autopilot for a Roku on the admin page. On Android TV, press Watch on the TV.</p>`}
    <button data-a="done">✓ Mark as watched</button><button data-a="skip">Skip this episode</button>
    ${slot.binge ? `<button data-a="stopbinge">Stop binge</button>` : ""}<button data-a="close">Close</button></div>`);
  $("#sheetBody").querySelectorAll("[data-roku]").forEach((b) => (b.onclick = () => run(async () => {
    const r = await api("POST", "/playback/remote-launch", { slot_id: slot.id, device_id: b.dataset.roku }); closeSheet(); toast(r.text || "Opening on the Roku");
  })));
  $("#sheetBody").querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => run(async () => {
    const a = b.dataset.a;
    if (a === "done") { await api("POST", "/history/mark", { item_type: slot.item.type, item_id: slot.item.id, status: "completed" }); toast("Marked as watched"); }
    if (a === "skip") { await api("POST", `/slots/${slot.id}/skip`); toast("Skipped"); }
    if (a === "stopbinge") { await api("DELETE", "/binge"); toast("Binge stopped. Back to your schedule."); }
    closeSheet(); refresh();
  })));
}

// ---------- Home ----------
async function Home() {
  $("#main").innerHTML = `<p class="muted">Loading…</p>`;
  let h; try { h = await api("GET", "/home"); } catch (e) { return; }
  S.tz = h.timezone || S.tz;
  const all = [h.now, ...h.up_next].filter(Boolean);
  const when = (s) => s.anytime ? "Next" : fmtTime(s.starts_at);
  let html = "";
  if (h.now) {
    const n = h.now;
    html += `<div class="card hero" ${bg(n.item.backdrop_url || art(n.item))}><div>
      <div class="gold">${n.binge ? '<span class="pill">BINGE</span> ' : ""}Now · ${esc(when(n))} · ${esc(n.channel)}</div>
      <h1>${esc(epLabel(n.item))}</h1><div>${esc(n.item.title || "")}</div>
      <div class="muted">${n.item.provider_name ? "On " + esc(n.item.provider_name) : "No service chosen"}</div>
      <div class="btns"><button class="primary" data-slot="0">▶ Watch / options</button>${n.binge ? `<button id="stopBinge">Stop binge</button>` : ""}</div></div></div>`;
  } else html += `<h2>Nothing on yet</h2><p class="muted">Add shows in Shows, then make a channel in Channels.</p>`;
  if (h.up_next.length) {
    html += `<h2>Up next</h2><div class="scroll">` + h.up_next.map((s, i) => `<div class="card" data-slot="${i + 1}">
      <div class="still" ${bg(art(s.item))}></div><div class="pad"><div class="gold">${esc(when(s))} · ${esc(s.channel)}</div>
      <div class="ell"><b>${esc(epLabel(s.item))}</b></div><div class="muted ell">${esc(s.item.title || " ")}</div></div></div>`).join("") + `</div>`;
  }
  html += `<h2>Binge a show</h2><p class="muted">Watch one show or franchise back to back. When you stop, your regular channels carry on from the next episode you haven't seen.</p>
    <button class="gold" id="bingePick" style="width:100%">🍿 Start a binge</button>`;
  $("#main").innerHTML = html;
  document.querySelectorAll("[data-slot]").forEach((el) => (el.onclick = () => slotActions(all[+el.dataset.slot])));
  const sb = $("#stopBinge"); if (sb) sb.onclick = (e) => { e.stopPropagation(); run(async () => { await api("DELETE", "/binge"); refresh(); }, "Binge stopped. Back to your schedule."); };
  $("#bingePick").onclick = bingePicker;
}

async function bingePicker() {
  const [lib, fr] = await Promise.all([api("GET", "/library"), api("GET", "/franchises").catch(() => [])]);
  sheet(`<h3>What do you want to binge?</h3><div class="list" style="margin-top:12px">` +
    fr.map((f) => `<button data-bf="${f.id}">🎞 ${esc(f.name)} <span class="muted">(franchise)</span></button>`).join("") +
    lib.map((e) => `<button data-bs="${e.show.id}">${esc(e.show.title)} <span class="muted">· next ${esc(briefLabel(e.next_episode))}</span></button>`).join("") +
    `<button data-a="close">Cancel</button></div>`);
  $("#sheetBody").querySelectorAll("[data-bs],[data-bf]").forEach((b) => (b.onclick = () => startBinge(b.dataset.bf ? "franchise" : "show", b.dataset.bf || b.dataset.bs)));
  $("#sheetBody").querySelector("[data-a=close]").onclick = closeSheet;
}
function startBinge(type, id) {
  run(async () => { const r = await api("POST", "/binge", { source_type: type, source_id: id }); closeSheet(); go("home"); toast("Bingeing " + r.title + ". It's on Home on your TVs."); });
}

// ---------- Shows ----------
async function Shows() {
  $("#main").innerHTML = `<h2>My Shows</h2><button class="primary" id="addShow" style="width:100%">+ Add a show</button><div id="lib" style="margin-top:14px"><p class="muted">Loading…</p></div>`;
  $("#addShow").onclick = searchShows;
  let lib; try { lib = await api("GET", "/library"); } catch (e) { return; }
  $("#lib").innerHTML = lib.length ? lib.map((e, i) => `<div class="card pad row" data-e="${i}"><div class="poster" ${bg(e.show.poster_url)}></div>
     <div class="grow"><h3 class="ell">${esc(e.show.title)}</h3><div class="muted">Next: ${esc(briefLabel(e.next_episode))}</div>
     <div class="muted">${e.watched_count}/${e.show.episode_count} watched · ${esc(provName(e.preferred_provider))}</div></div><b>›</b></div>`).join("")
    : `<p class="muted">No shows yet.</p>`;
  document.querySelectorAll("[data-e]").forEach((el) => (el.onclick = () => showActions(lib[+el.dataset.e])));
}
const provName = (slug) => (S.providers.find((p) => p.slug === slug) || {}).name || (slug ? slug : "No service chosen");

function showActions(e) {
  sheet(`<h3>${esc(e.show.title)}</h3><div class="muted">Next: ${esc(briefLabel(e.next_episode))}</div><div class="list" style="margin-top:14px">
    <button class="gold" data-a="binge">🍿 Binge this show</button><button data-a="service">Service: ${esc(provName(e.preferred_provider))}</button>
    <button data-a="seen">I've already watched up to…</button><button data-a="remove">Remove from My Shows</button><button data-a="close">Close</button></div>`);
  $("#sheetBody").querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => {
    const a = b.dataset.a;
    if (a === "close") return closeSheet();
    if (a === "binge") return startBinge("show", e.show.id);
    if (a === "remove") return run(async () => { if (!confirm("Remove " + e.show.title + "?")) return; await api("DELETE", "/library/" + e.id); closeSheet(); refresh(); }, "Removed");
    if (a === "service") {
      sheet(`<h3>Where do you watch ${esc(e.show.title)}?</h3><div class="list" style="margin-top:12px">` +
        S.providers.filter((p) => p.kind !== "youtube").map((p) => `<button data-p="${p.slug}">${esc(p.name)}</button>`).join("") + `</div>`);
      $("#sheetBody").querySelectorAll("[data-p]").forEach((x) => (x.onclick = () => run(async () => { await api("PATCH", "/library/" + e.id, { preferred_provider: x.dataset.p }); closeSheet(); refresh(); }, "Saved")));
      return;
    }
    if (a === "seen") return pickEpisode(e.show.id, "Pick the last episode you've seen", (ep) => run(async () => {
      await api("POST", "/history/mark-up-to", { episode_id: ep.id }); closeSheet(); refresh(); }, "Got it. TVShuffle picks up after that one."));
  }));
}

async function pickEpisode(showId, title, onPick) {
  const d = await api("GET", "/shows/" + showId);
  const eps = []; d.seasons.forEach((s) => s.episodes.forEach((ep) => eps.push(ep)));
  sheet(`<h3>${esc(title)}</h3><div class="list" style="margin-top:12px">` + d.seasons.map((s) => `<div class="gold" style="margin:12px 0 6px">Season ${s.season}</div>` +
    s.episodes.map((ep) => `<button data-ep="${ep.id}">${ep.episode != null ? "E" + ep.episode : "Special"} · ${esc(ep.title || "")}${ep.status === "completed" ? " ✓" : ""}</button>`).join("")).join("") + `</div>`);
  $("#sheetBody").querySelectorAll("[data-ep]").forEach((b) => (b.onclick = () => onPick(eps.find((x) => x.id === b.dataset.ep))));
}

function searchShows() {
  sheet(`<h3>Add a show</h3><form id="sf" class="row" style="margin-top:12px"><input name="q" placeholder="Show name" autofocus><button class="primary">Search</button></form><div id="sr" class="list" style="margin-top:12px"></div>`);
  $("#sf").onsubmit = (ev) => { ev.preventDefault(); run(async () => {
    const q = new FormData(ev.target).get("q"); if (!q) return;
    const r = await api("GET", "/catalog/search?q=" + encodeURIComponent(q));
    $("#sr").innerHTML = r.results.map((c, i) => `<button data-c="${i}" ${c.in_library ? "disabled" : ""}><div class="row"><div class="poster" ${bg(c.poster_url)}></div>
      <div class="grow"><b>${esc(c.title)}</b> <span class="muted">${c.year_start || ""}${c.network ? " · " + esc(c.network) : ""}${c.in_library ? " · added" : ""}</span></div></div></button>`).join("") +
      `<p class="muted">Show data from TVmaze (tvmaze.com), CC BY-SA 4.0</p>`;
    $("#sr").querySelectorAll("[data-c]").forEach((b) => (b.onclick = () => run(async () => {
      b.disabled = true; await api("POST", "/library", { show_external: { source: "tvmaze", id: r.results[+b.dataset.c].external_id } }); closeSheet(); go("shows");
    }, "Added. Set its service in My Shows if it's wrong.")));
  }); };
}

// ---------- Channels ----------
async function Channels() {
  $("#main").innerHTML = `<h2>My Channels</h2><button class="primary" id="newCh" style="width:100%">+ New channel</button><div id="chs" style="margin-top:14px"><p class="muted">Loading…</p></div>`;
  $("#newCh").onclick = () => { const n = prompt("Channel name", "My Evening Channel"); if (n) run(async () => { await api("POST", "/channels", { name: n, schedule: { kind: "anytime", start_time_local: "20:00" } }); refresh(); }, "Channel made"); };
  let chs; try { chs = await api("GET", "/channels"); } catch (e) { return; }
  $("#chs").innerHTML = chs.length ? chs.map((c, ci) => {
    const sc = c.schedules[0];
    const when = !sc ? "No schedule" : sc.kind === "anytime" ? "Anytime (no set time)" : "Every night at " + fmt24(sc.start_time_local);
    return `<div class="card pad"><div class="row"><div class="grow"><h3>${esc(c.name)}</h3><div class="muted">${esc(when)}</div></div></div>` +
      c.items.map((it, i) => `<div class="row" style="margin-top:10px"><div class="poster" style="width:40px;height:58px;${it.image_url ? `background-image:url('${esc(it.image_url)}')` : ""}"></div>
        <div class="grow"><div class="ell">${i + 1}. ${esc(it.title)}</div><div class="muted ell">${esc(it.source_type === "youtube_channel" ? (it.next_video_title || "No new videos") : it.finished ? "Finished" : "Next: " + briefLabel(it.next_episode))}</div></div>
        <button class="small" data-up="${ci}:${i}" ${i === 0 ? "disabled" : ""}>▲</button><button class="small" data-down="${ci}:${i}" ${i === c.items.length - 1 ? "disabled" : ""}>▼</button>
        <button class="small" data-item="${ci}:${i}">⋯</button></div>`).join("") +
      `<div class="btns"><button data-add="${ci}">+ Show</button><button data-addf="${ci}">+ Franchise</button><button data-addy="${ci}">+ YouTube</button>
       <button data-time="${ci}">Time</button><button data-ren="${ci}">Rename</button><button data-del="${ci}">Delete</button></div></div>`;
  }).join("") : `<p class="muted">No channels yet.</p>`;
  const at = (s) => s.split(":").map(Number);
  const reorder = (c, from, to) => run(async () => { const ids = c.items.map((x) => x.id); const [m] = ids.splice(from, 1); ids.splice(to, 0, m); await api("PUT", `/channels/${c.id}/items/order`, { item_ids: ids }); refresh(); });
  document.querySelectorAll("[data-up]").forEach((b) => (b.onclick = () => { const [ci, i] = at(b.dataset.up); reorder(chs[ci], i, i - 1); }));
  document.querySelectorAll("[data-down]").forEach((b) => (b.onclick = () => { const [ci, i] = at(b.dataset.down); reorder(chs[ci], i, i + 1); }));
  document.querySelectorAll("[data-item]").forEach((b) => (b.onclick = () => { const [ci, i] = at(b.dataset.item); itemActions(chs[ci], chs[ci].items[i]); }));
  document.querySelectorAll("[data-add]").forEach((b) => (b.onclick = () => addToChannel(chs[+b.dataset.add], "show")));
  document.querySelectorAll("[data-addf]").forEach((b) => (b.onclick = () => addToChannel(chs[+b.dataset.addf], "franchise")));
  document.querySelectorAll("[data-addy]").forEach((b) => (b.onclick = () => addToChannel(chs[+b.dataset.addy], "youtube_channel")));
  document.querySelectorAll("[data-time]").forEach((b) => (b.onclick = () => pickTime(chs[+b.dataset.time])));
  document.querySelectorAll("[data-ren]").forEach((b) => (b.onclick = () => { const c = chs[+b.dataset.ren]; const n = prompt("New name", c.name); if (n) run(async () => { await api("PATCH", "/channels/" + c.id, { name: n }); refresh(); }, "Renamed"); }));
  document.querySelectorAll("[data-del]").forEach((b) => (b.onclick = () => { const c = chs[+b.dataset.del]; if (confirm("Delete " + c.name + "?")) run(async () => { await api("DELETE", "/channels/" + c.id); refresh(); }, "Deleted"); }));
}

function itemActions(c, it) {
  const isShow = it.source_type === "show", isFr = it.source_type === "franchise";
  sheet(`<h3>${esc(it.title)}</h3><div class="list" style="margin-top:12px">
    ${isShow || isFr ? `<button class="gold" data-a="binge">🍿 Binge it</button>` : ""}
    ${isShow ? `<button data-a="from">Start from an episode…</button>` : ""}
    ${isFr ? `<a class="btn" style="display:block;margin-bottom:8px" href="/admin/channels">Start from an episode… (opens the admin page)</a>` : ""}
    <button data-a="remove">Remove from ${esc(c.name)}</button><button data-a="close">Close</button></div>`);
  $("#sheetBody").querySelectorAll("[data-a]").forEach((b) => (b.onclick = () => {
    const a = b.dataset.a;
    if (a === "close") return closeSheet();
    if (a === "binge") return startBinge(it.source_type, it.source_id);
    if (a === "remove") return run(async () => { await api("DELETE", `/channels/${c.id}/items/${it.id}`); closeSheet(); refresh(); }, "Removed");
    if (a === "from") return pickEpisode(it.source_id, "Play from which episode?", (ep) => run(async () => {
      await api("POST", `/channels/${c.id}/items/${it.id}/cursor`, { episode_id: ep.id }); closeSheet(); refresh(); }, "Next up changed"));
  }));
}

async function addToChannel(c, type) {
  let opts = [];
  if (type === "show") opts = (await api("GET", "/library")).map((e) => ({ id: e.show.id, name: e.show.title }));
  if (type === "franchise") opts = (await api("GET", "/franchises")).flatMap((f) => [{ id: f.id, name: f.name + " (air order)", mode: "franchise" }].concat(f.has_story_order ? [{ id: f.id, name: f.name + " (story order)", mode: "story" }] : []));
  if (type === "youtube_channel") opts = (await api("GET", "/youtube/follows").catch(() => [])).map((f) => ({ id: f.channel.id, name: f.channel.title }));
  const have = new Set(c.items.map((x) => x.source_id));
  opts = opts.filter((o) => type === "franchise" || !have.has(o.id));
  sheet(`<h3>Add to ${esc(c.name)}</h3><div class="list" style="margin-top:12px">` +
    (opts.length ? opts.map((o, i) => `<button data-o="${i}">${esc(o.name)}</button>`).join("") : `<p class="muted">Nothing to add. ${type === "franchise" ? "Make a franchise in More first." : type === "show" ? "Add shows in Shows first." : "Follow YouTube channels on the TV first."}</p>`) +
    `<button data-a="close">Cancel</button></div>`);
  $("#sheetBody").querySelector("[data-a=close]").onclick = closeSheet;
  $("#sheetBody").querySelectorAll("[data-o]").forEach((b) => (b.onclick = () => run(async () => {
    const o = opts[+b.dataset.o]; const body = { source_type: type, source_id: o.id }; if (o.mode) body.chronology_mode = o.mode;
    await api("POST", `/channels/${c.id}/items`, body); closeSheet(); refresh(); }, "Added")));
}

function pickTime(c) {
  const sc = c.schedules[0]; if (!sc) return;
  const times = ["17:00", "17:30", "18:00", "18:30", "19:00", "19:30", "20:00", "20:30", "21:00", "21:30", "22:00", "22:30", "23:00"];
  sheet(`<h3>When does ${esc(c.name)} play?</h3><div class="list" style="margin-top:12px"><button class="gold" data-t="any">Anytime (no set time)</button>` +
    times.map((t) => `<button data-t="${t}">Every night at ${fmt24(t)}</button>`).join("") + `</div>`);
  $("#sheetBody").querySelectorAll("[data-t]").forEach((b) => (b.onclick = () => run(async () => {
    await api("PATCH", "/schedules/" + sc.id, b.dataset.t === "any" ? { kind: "anytime" } : { kind: "nightly", start_time_local: b.dataset.t }); closeSheet(); refresh(); }, "Saved")));
}

// ---------- Schedule ----------
async function Schedule() {
  $("#main").innerHTML = `<h2>Next two days</h2><div id="g"><p class="muted">Loading…</p></div>`;
  const now = new Date(), later = new Date(Date.now() + 2 * 86400e3);
  let g; try { g = await api("GET", `/guide?from=${now.toISOString()}&to=${later.toISOString()}`); } catch (e) { return; }
  $("#g").innerHTML = g.slots.length ? g.slots.map((s, i) => `<div class="card pad row" data-s="${i}"><div class="thumb" ${bg(art(s.item))}></div>
    <div class="grow"><div class="gold">${s.binge ? "Binge · " : ""}${esc(s.anytime ? "In line" : fmtTime(s.starts_at))} · ${esc(s.channel)}</div>
    <div class="ell"><b>${esc(epLabel(s.item))}</b></div><div class="muted ell">${esc(s.item.title || "")}</div></div></div>`).join("") : `<p class="muted">Nothing scheduled.</p>`;
  document.querySelectorAll("[data-s]").forEach((el) => (el.onclick = () => slotActions(g.slots[+el.dataset.s])));
}

// ---------- More ----------
async function More() {
  $("#main").innerHTML = `<h2>Franchises</h2><p class="muted">Connected shows played as one list (for example Chicago Fire, Med and P.D.).</p>
    <div id="frs"><p class="muted">Loading…</p></div><button class="primary" id="newFr" style="width:100%">+ New franchise</button>
    <h2>Setup pages</h2><div class="list">
    <a class="btn" style="display:block;margin-bottom:8px" href="/admin/franchises">Franchise details: crossovers and story order</a>
    <a class="btn" style="display:block;margin-bottom:8px" href="/admin/roku-links">Service links (open shows directly)</a>
    <a class="btn" style="display:block;margin-bottom:8px" href="/admin/channels">Start a channel from a certain episode</a>
    <a class="btn" style="display:block;margin-bottom:8px" href="/admin">Admin: devices, pairing, YouTube setup</a></div>
    <h2>Add to your home screen</h2><p class="muted">In Chrome, tap ⋮ then "Add to Home screen". On iPhone Safari, tap Share then "Add to Home Screen". It then opens like an app.</p>
    <button id="out" style="width:100%;margin-top:8px">Sign out</button>`;
  $("#out").onclick = async () => { await fetch("/app/logout", { method: "POST" }); showLogin(); };
  $("#newFr").onclick = newFranchise;
  let fr; try { fr = await api("GET", "/franchises"); } catch (e) { return; }
  $("#frs").innerHTML = fr.map((f) => `<div class="card pad"><h3>${esc(f.name)}</h3><div class="muted">${esc(f.shows.map((s) => s.title).join(", "))} · ${f.episode_count} episodes${f.has_story_order ? " · story order" : ""}</div>
    <div class="btns"><button class="gold" data-bf="${f.id}">🍿 Binge</button><a class="btn" href="/admin/franchises/${f.id}">Details</a></div></div>`).join("") || `<p class="muted">No franchises yet.</p>`;
  document.querySelectorAll("[data-bf]").forEach((b) => (b.onclick = () => startBinge("franchise", b.dataset.bf)));
}

async function newFranchise() {
  const lib = await api("GET", "/library");
  sheet(`<h3>New franchise</h3><label>Name</label><input id="frn" placeholder="One Chicago"><label>Shows (add them in Shows first)</label>` +
    lib.map((e) => `<label style="display:flex;gap:10px;align-items:center;color:var(--t)"><input type="checkbox" value="${e.show.id}" style="width:auto"> ${esc(e.show.title)}</label>`).join("") +
    `<div class="btns"><button class="primary" id="frs2">Create</button><button id="frc">Cancel</button></div>`);
  $("#frc").onclick = closeSheet;
  $("#frs2").onclick = () => run(async () => {
    const ids = [...$("#sheetBody").querySelectorAll("input[type=checkbox]:checked")].map((x) => x.value);
    const name = $("#frn").value.trim(); if (!name || !ids.length) throw new Error("Give it a name and tick at least one show");
    await api("POST", "/franchises", { name, show_ids: ids }); closeSheet(); refresh(); }, "Franchise made");
}

start();
