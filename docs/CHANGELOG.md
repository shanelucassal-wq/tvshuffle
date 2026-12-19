# Changelog

All notable changes to TVShuffle are recorded here.

## [Unreleased]

### 2026-12-19: Binge mode and phone app (backend 0.8.0, Android 0.4.1, Roku 0.9)
* Binge: `GET/POST/DELETE /v1/binge`. A binge is a hidden one-item "anytime" channel for a show or franchise, starting at the furthest regular cursor. Every episode watched during it moves the regular channels on (history already does this), so stopping returns to the regular schedule on the next unwatched episode. One binge at a time; hidden from `/channels` and Home's channel list; Home puts binge programs first with `Slot.binge = true`. Additive: no existing endpoint changed shape.
* Phone app at `/app` (web page, add to home screen; no app store): sign in with the admin email and password (60-day cookie). Shows, channels (add/remove/reorder/time/rename/delete, start from an episode), franchises, schedule, binge, mark watched, skip, and "Play on Roku" through Autopilot. API calls use the owner cookie plus an `X-TVS-Web: 1` header (no CORS, so other sites can't send it); they appear as one "Phone app" device.
* `RemoteLaunchIn.device_id` (optional): lets the phone app open a program on one of the owner's Rokus. Ignored for TV callers.
* Android 0.4.1: "Binge" on each My Shows row and each show/franchise in a channel; "Stop binge" on the Now banner during a binge. Nothing removed.
* Roku 0.9: "Binge this show" in the show menu, "Binge this" in the channel item menu, "Stop binge" when a binge program is selected. Nothing removed.

### 2026-12-19: New look (backend 0.7.0, Android 0.4.0, Roku 0.8)
* Brand art drawn by `scripts/make_brand_art.py` (logo, Roku icons and splash, Android TV banner and icon, admin logo). Cinema palette: near-black, red, gold. Colours stay in branding.json / branding.xml / Branding.brs.
* Backend: migration 0008 (`shows.backdrop_url`, `episodes.image_url`) from TVmaze; one-time background backfill for existing shows; artwork fields on slots (`thumbnail_url`, `poster_url`, `backdrop_url`), channel items (`image_url`), episodes (`image_url`) and shows (`backdrop_url`). Additive only.
* Android 0.4.0: Coil image loading; big "Now" banner with the show's art; picture cards for Up next, posters in My Shows and channels, thumbnails in Schedule and YouTube; every button a fixed width.
* Roku 0.8: logo header, red focus bar, picture panel and faint backdrop for the focused row.
* Admin: service links page lists shows without a link first, with a "Find it on <service>" search link. `scripts/autostart-on.bat` / `autostart-off.bat` start the server at Windows sign-in.

### 2026-12-19: Backend 0.6.4
* Roku: Prime Video links are sent with `mediaType=movie` (the form reported to work for Prime's Roku app, with an ASIN from an amazon.com/gp/video/detail/B0... page). Untested. Other services unchanged.

### 2026-12-19: Backend 0.6.3
* Android: a Peacock **episode** link (a peacocktv.com `/watch/...` or `/watch-online/...` episode page) is now sent as Peacock's own `https://www.peacocktv.com/deeplink?deeplinkData={"pvid":<id>,"type":"PROGRAMME","action":"PLAY"}` form, which is the only https pattern Peacock's Android app accepts. Format from community reports, untested. Other services and Roku unchanged.

### 2026-12-19: Backend 0.6.2
* Admin page `/admin/channels`: type the episode a show or franchise should play next (for example `S03E05` or `Chicago Fire S03E05`). Same effect as the existing cursor jump; tonight re-plans. No app changes.

### 2026-12-19: Anytime channels (backend 0.6.1, Android 0.3.9, Roku 0.7)
* Backend: migration 0007; schedule kind `anytime` plays the lineup from whenever you press Watch, continuing the rotation; `Slot.anytime`.
* Android 0.3.9 and Roku 0.7: "Anytime (no set time)" choice under Time; new channels start as Anytime; slots show "Next" instead of a clock time. Untested on devices.

### 2026-12-19: Phase 4 franchise chronology (backend 0.6.0, Android 0.3.8, Roku 0.6)
* Backend: migration 0006; chronology engine; franchise channel items; crossover parts in single-show channels; `/v1/franchises`; admin franchise pages; `EpisodeBrief.show`.
* Android 0.3.8: "Add franchise" in My Channels; next-episode labels show the other show's name. Roku 0.6: "+ Add a franchise".

### 2026-12-18: Service links (backend 0.5.0, Android 0.3.7)
* Backend: migration 0005 (`service_links`, `roku_link_tests`); admin page `/admin/roku-links` to paste show/episode links, test them on a Roku and record what happened.
* Roku Autopilot: episode link → `mediaType=episode`, show link → `mediaType=series`, none → plain app launch (the 0.4.2 Roku Search launch is removed). YouTube uses `mediaType=live`.
* `/playback/resolve` (Android): optional `deep_link` plan with `uri` and `link_level` before `open_app`, only when a link is saved. Additive; older apps skip it.
* Android 0.3.7: opens a `deep_link` plan in the service's app, falling back to the existing app launch. Nothing else changed.

### 2026-12-18: Backend 0.4.2
* Roku Autopilot opens the show itself through Roku Search (ECP `search/browse` with `launch=true`, the show's title, season and the chosen app). If the app doesn't come up within 8 s, it falls back to opening the app's home page. Roku has no way to pick the episode.

### 2026-12-18: Android 0.3.6
* TVShuffle Auto: when a program or video ends, an "Up next" card counts down 10 seconds with Play now / Stop (Back also stops) before opening the next one.

### 2026-12-18: Android 0.3.5
* TVShuffle Auto: YouTube videos end 2.5 s before the end (any length), checked every second, so TVShuffle takes over before YouTube's own autoplay starts a random video.

### 2026-12-18: Quick lineup reordering (backend 0.4.1, Android 0.3.4, Roku 0.5)
* Backend: reordering a channel now re-plans the not-yet-started part of tonight's running block too (watched, skipped and playing programs stay put). Previously a reorder only affected future nights.
* Android: ▲ / ▼ buttons beside each show in My Channels.
* Roku: choosing a show in a channel opens Move up / Move down / Move to top / Move to bottom / Remove; the moved show stays selected so OK repeats the move.
* Earlier today: Android 0.3.2 (full-screen player) and 0.3.3 (YouTube opens in the official YouTube app by default; in-app player optional).

### 2026-12-18: TVShuffle Auto and Roku Autopilot (backend 0.4.0, Android 0.3.1, Roku 0.4)
* Android: `standard` and `auto` editions; Autopilot (media-session end detection) in TVShuffle Auto; "Play channel".
* Backend: migration 0004 (device LAN address, Roku Autopilot switch); `/v1/devices/me/network`; `/v1/playback/remote-launch`; ECP client and Roku Autopilot watcher loop; admin page switch.
* Roku: reports its address; uses remote launch when Autopilot is on.
* CI builds and publishes both Android editions.

### 2026-12-18: Phase 3 YouTube (v0.3.0)
* Backend: migration 0003 (app settings, encrypted secrets, YouTube channels/videos/follows); Google device sign-in; subscriptions, follows, upload discovery (background every ~2 h), queues; YouTube channels inside TVShuffle channels; `/v1/playback/next`; `reported_by` on session outcomes; admin page YouTube client form. New dependency: `cryptography`.
* Android 0.3.0: YouTube screen, sign-in code screen, in-app YouTube player (official IFrame API) that plays videos back to back and continues a channel's lineup.
* Roku 0.3.0: YouTube screen (connect, add channels, mark watched/skip), YouTube channels in My Channels.

### 2026-12-18: Phase 2 device test passed
* Live TVmaze search/import, channel creation, Peacock app hand-off, "Did you finish?" and episode advance verified on the TVision Android TV box; Roku shows the same progress.
* Android 0.2.2 (not yet delivered): search errors now show inside the search dialog instead of hanging on "Searching".

### 2026-12-18: Phase 2 programming engine (v0.2.0)
* Backend: migration 0002 (shows, seasons, episodes, library entries, channels, channel items, cursors, schedules, schedule items, viewing history, playback sessions); TVmaze importer; library, history, channel, schedule, guide, home, slot-skip and playback endpoints; Android app package data for 11 providers (unverified).
* Android TV and Roku apps: Home, My Shows, My Channels, Schedule; app hand-off (Android) or instructions (Roku); "Did you finish?" prompt.
* Android minSdk raised to 26 (Android 8.0) for java.time.

### 2026-12-18: Phase 1 device test passed
* Backend running on the owner's Windows PC; Roku TV (TCL 43S310R) and TVision Android TV box both paired and show profiles.
* Added `scripts/run-backend.bat` (Command Prompt) and documented the Windows Firewall python.exe block-rule fix.

### 2026-12-18: Phase 1 foundation
* Backend: FastAPI app, SQLAlchemy models and Alembic migration for users, profiles, devices, pairing codes, preferences, providers, provider capabilities, link templates and provider accounts.
* Device pairing flow, owner admin page (setup, sign-in, approve codes, revoke devices), profile management with PINs, preferences, declared subscriptions.
* Provider capability data for 11 providers across Android TV, Google TV and Roku.
* `shared/openapi.yaml` generated contract; CI workflow for backend, Android and Roku.
* Android TV / Google TV app shell (Kotlin, Compose for TV) and Roku channel shell (SceneGraph) covering connect, pair, choose profile.
* Scripts: run backend on Windows/macOS/Linux, export OpenAPI, package and sideload Roku channel.

### 2026-12-17: Phase 0
* Added Phase 0 report, architecture, database schema, API contracts draft, provider capability research, known limitations, development plan, test plan and project status.
* No code written. No services purchased. No accounts created.
