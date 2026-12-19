# TVShuffle Known Limitations

**Status:** Identified in Phase 0 research. Each will be re checked during implementation and testing.

## Platform limitations

1. **Roku cannot launch other apps.** Roku's developer rules prohibit apps from issuing ECP commands, which is the only content launch mechanism. TVShuffle on Roku shows what to watch and records what you watched; you open the provider app yourself.
2. **Roku cannot play YouTube inside TVShuffle.** YouTube items on Roku are watched in the YouTube channel and confirmed in TVShuffle.
3. **No automatic return to TVShuffle** on any platform after a provider app plays. The user returns with Back or Home.
4. **No automatic "next episode" across apps.** A TV night of three different providers requires one handoff per show.
5. **Roku has no emulator.** Roku development needs a physical Roku in developer mode.

## Provider limitations

6. **No paid streaming service exposes playback status or resume position** to third party apps. TVShuffle never claims exact resume for these; watched state comes from the user's confirmation.
7. **Deep link formats are unofficial** and can change with any provider app update.
8. **Provider episode IDs are not available from free metadata.** Episode level links require manual entry; otherwise TVShuffle opens the show or the app.
9. **YouTube TV** is launch only on Android TV at best; no guide, DVR or recording API was found.
10. **Regional availability data** (from TMDB with JustWatch attribution) can be stale or incomplete.

## YouTube limitations

11. **No access to YouTube watch history.** TVShuffle only knows about videos watched through TVShuffle or marked watched in it.
12. **Shorts are detected heuristically** (duration and aspect hints), not by an official flag.
13. **Daily API quota** (default 10,000 units) limits how often subscriptions can be polled; fine for a household, a real constraint at commercial scale.
14. **Ads play as normal** in YouTube's player; TVShuffle does not and will not alter them.
15. **Some videos are not embeddable**; on Android TV these fall back to a handoff to the YouTube app.

## Data limitations

16. **Story chronology and crossover data are curated**, not from any API. Orders are labeled confirmed, likely or estimated.
17. **Runtimes are approximate**, so schedule end times are estimates.

## Licensing limitations

18. **TMDB and JustWatch data are licensed for non commercial use.** Commercial release requires new agreements (Phase 8).
19. **Google OAuth app verification** is not needed while the owner is the only test user; distribution to others would require it.

## Phase 1 limitations

* **Backend must be reachable on the home network.** TVs are pointed at the PC's LAN address by hand (no automatic discovery yet). If the PC's IP changes, give it a DHCP reservation in the router.
* **Plain HTTP on the LAN.** Android allows cleartext traffic for this reason. HTTPS is required before any use outside the home network.
* **Profile PINs are a convenience lock, not security.** The server checks the PIN on unlock, but any paired device of the same account can call profile APIs directly.
* **One owner account per server.** Additional household members use profiles, not separate accounts.
* **Offline caching (Room, WorkManager) is not in the Phase 1 shell**; it arrives with the Phase 2 screens that need it.

* **Windows Firewall can silently block TVs.** If you click Cancel on Windows' first firewall prompt for Python, Windows saves *block* rules for python.exe, which override an allow rule for port 8000. Fix (administrator Command Prompt): `netsh advfirewall firewall delete rule name="python.exe"` then `netsh advfirewall firewall add rule name="TVShuffle" dir=in action=allow protocol=TCP localport=8000`. Found during the owner's first device test, 2026-12-18.
* **Tailscale on the server PC** did not interfere with LAN access in the owner's setup.

## Hosting

* **Xbox developer mode is not a good backend host (assessment, not tested).** Developer mode runs UWP apps, which are suspended when not in the foreground and have no supported way to run a Python server as a long-lived background service. The home PC (or any always-on PC or mini PC) remains the recommended host. Re-assess only if the owner wants it.

## Phase 2 limitations

* **Opening an app is not playing an episode.** On Android TV, TVShuffle opens the streaming app's home screen; you pick the episode. Episode-level deep links are Phase 5 work and depend on each provider.
* **Streaming app package names are unverified** until tested on the owner's devices; if an app isn't found, TVShuffle falls back to instructions.
* **Show metadata comes from TVmaze.** Coverage of US TV is very good, but episode runtimes are sometimes missing (TVShuffle then assumes the show's average, or 30 minutes).
* **"Which service has this show" is a guess** from the show's network (e.g. CBS shows suggest Paramount+). Always check it in My Shows.
* **Story and franchise order** are accepted settings but behave like broadcast order until Phase 4.
* **Start times are picked from a fixed list** (5:00 PM to 11:00 PM, every half hour) in the TV apps; any time can be set through the API.

## Phase 3 limitations (YouTube)
* Not yet tested against live Google services or on the owner's TVs; tests use a fake Google/YouTube.
* The owner must create a free Google Cloud project and OAuth client (docs/YOUTUBE-SETUP.md). An unverified app shows Google's warning screen at sign-in and is capped at 100 users; an app left in "Testing" loses sign-in after 7 days.
* Shorts detection is an estimate (3 minutes or less); the API has no Shorts flag.
* Live streams and videos whose owners block embedding are left out of queues (they can't play in the embedded player).
* Watch history from the YouTube app is not visible to TVShuffle (YouTube API limitation).
* Resume position for YouTube is not saved yet: leaving a video part-way restarts it next time.
* Roku can't play YouTube inside TVShuffle or open the YouTube app (Roku policy).
* The YouTube player's behaviour inside Android System WebView on older TVs (e.g. Android 10) must be confirmed on the device.
* If backend/.secret_key is lost, the stored YouTube secret and sign-ins can't be decrypted: re-enter the client on the admin page and reconnect.

## TVShuffle Auto / Roku Autopilot limitations (personal build; see TVSHUFFLE-AUTO.md)
* Untested on devices. Which streaming apps publish usable now-playing data (Android) or position (Roku) is unknown until tested app by app.
* The viewer still chooses the episode inside each streaming app; no episode deep links are used yet.
* Android setup needs two adb commands (notification access and "display over other apps").
* Roku needs "Control by mobile apps" enabled and the PC server running; Roku app ids are matched by installed app name, falling back to well-known ids (unverified).
* Not suitable for app-store distribution.

## Phase 4 limitations (franchise chronology)
* No franchise, crossover or story-order data ships with TVShuffle. The owner builds franchises and records crossovers on the admin page; there is no free, licensed source of crossover or in-universe chronology data.
* Air order relies on TVmaze airstamps. Episodes with only a date are placed at the end of that day and marked "estimated"; episodes with no date go last.
* "Nights aired back to back" suggestions mostly reflect a shared schedule, not crossovers; they are only hints.
* Story orders are pasted as "Show S01E05" lines; lines that don't match an episode in TVShuffle are reported and skipped.
* Crossover parts from another show are pulled into a single-show channel only when that show's episodes are in TVShuffle (add it to My Shows).
* Franchises are shared by all profiles on the server.
