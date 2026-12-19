# TVShuffle Project Status

**Last updated:** 2026-12-19
**Current phase:** Phase 4 (franchise chronology) built 2026-12-19 as backend 0.6.0 / Android 0.3.8 / Roku 0.6; automated tests pass; NOT tested on devices. The owner chose to skip device testing of service links (backend 0.5.0) and Phase 4 for now.

## Device-confirmed by the owner (2026-12-18)
* Phase 2 lineup, hand-offs, "Did you finish?", cross-device sync. Quick reorder (Android ▲/▼, Roku move menu).
* YouTube sign-in and subscriptions; YouTube in the official YouTube app; TVShuffle Auto end detection + 10 s Up next card.
* Roku Autopilot opens the service's app (home page only, before service links).

## Binge mode and phone app (backend 0.8.0, Android 0.4.1, Roku 0.9; built 2026-12-19; automated tests passing; NOT tested on devices)
* Binge a show or franchise from Android TV, Roku or the phone; stopping returns to the regular schedule at the next unwatched episode.
* Phone app at http://<PC address>:8000/app. Checked in a phone-sized browser here (sign-in, tabs, new channel, time picker); not yet on the owner's phone.

## Phase 4: Franchise chronology (built 2026-12-19; automated tests passing; NOT tested on devices)
* Data (migration 0006): franchises, memberships, crossover events + parts (required flag), story orderings + entries (confidence, source), owner corrections. No franchise is hard-coded and no franchise data is shipped.
* Engine (`app/services/chronology.py`): air order merged by TVmaze airstamp (confirmed) or date (estimated); crossover parts kept together in part order; optional story ordering; corrections applied last; validation (split or out-of-order crossover parts, missing air dates); same-night suggestions.
* Channels: new item type `franchise` (one cursor walks the merged order; modes `franchise`/`broadcast` = air order, `story`); show items pull in required crossover parts from other shows (`include_crossovers`, default on). Watching an episode advances every item that plays it.
* API: `GET/POST /v1/franchises`, `GET /v1/franchises/{id}`, `GET /v1/franchises/{id}/order?mode=`, `DELETE`. `EpisodeBrief.show` (other show's name).
* Admin (PC): `/admin/franchises` (create, add/remove shows, crossovers typed as lines or from suggestions, story order paste, move episodes, undo moves, delete).
* TV apps: Android 0.3.8 "Add franchise" button (air or story order); Roku 0.6 "+ Add a franchise". Nothing else changed in either app.
* Tests: 9 new backend tests (fictional three-show franchise); 79 backend tests pass.

## Service links (backend 0.5.0, Android 0.3.7; built 2026-12-19; NOT tested on devices)
* See PROVIDER-CAPABILITIES.md §2a. Admin `/admin/roku-links`.

## TVShuffle Auto and Roku Autopilot (owner-approved 2026-12-18; built, automated tests passing, NOT tested on devices)

* Android product flavors: `standard` (TVShuffle) and `auto` (TVShuffle Auto, `com.tvshuffle.tv.auto`), side by side.
* Auto: media-session end detection (EndDetector, unit tested), brings itself back and opens the next program; "Play channel" button.
* Roku Autopilot: per-Roku admin switch; Roku reports its LAN address; PC launches apps over ECP and polls `query/media-player` every 10 s; end → record + open next. 6 backend tests with a fake Roku.
* Setup: docs/TVSHUFFLE-AUTO.md. Limits: KNOWN-LIMITATIONS.md.

## Phase 3: YouTube (built, automated tests passing, NOT yet tested on the owner's TVs or against live Google)

* Owner enters a Google OAuth client (type "TVs and Limited Input devices") on the admin page; secret stored encrypted (Fernet key derived from the server secret). Setup steps: docs/YOUTUBE-SETUP.md.
* TV sign-in with Google's device flow (code shown on the TV, entered at google.com/device), scope youtube.readonly. Refresh token stored encrypted; disconnect revokes it.
* Subscriptions list, follow/unfollow channels (by subscription or handle), per-channel rules: newest/oldest first, exclude Shorts (estimated: 3 minutes or less), max videos, priority.
* Upload discovery: on follow, on "Check for new videos", and in the background about every 2 hours per channel.
* YouTube queue across channels (rotate, newest, priority modes); watched and skipped videos drop out.
* YouTube channels can be added to TVShuffle channels and mix with shows in the schedule.
* Android: YouTube screen; in-app player using the official IFrame Player API (Referer/origin set from the app id); plays back to back; when a channel's next program is a show, it hands off to that app. Finished videos are recorded as player_reported.
* Roku: YouTube screen to connect, follow, mark watched or skip (no playback: Roku policy).
* 54 backend tests now (9 YouTube, 6 Roku Autopilot) using a fake Google/YouTube; Android unit tests; Roku validated with BrighterScript.

## Phase 2 device test (2026-12-18, owner's TVs): PASSED

* Backend 0.2.0 on the owner's PC reached live TVmaze: searched and imported Survivor (744 episodes, suggested Paramount+) and The Blacklist (218 episodes, suggested Peacock).
* Android TV (TVision box, app 0.2.1): created "My Evening Channel" with both shows; Watch opened the Peacock app (package `com.peacocktv.peacockandroid` confirmed on this device); returning showed "Did you finish?"; "Yes" advanced The Blacklist to S1E2 and Home moved to Survivor S1E1.
* Roku (TCL 43S310R, channel 0.2.0): showed the same channel and the same progress (cross-device sync confirmed).
* Not yet exercised on devices: skip, start-time change, weekly/continuous schedules, the Roku watch flow. Covered by automated tests only.
* Lesson: Windows "Extract All" over an existing folder can skip files; the old 0.1.0 server kept running until the zip was re-extracted with "Replace the files".

## Phase 2 features

* My Shows: search and import shows from TVmaze (free, no key, CC BY-SA attribution shown), episodes with watched status, provider suggestion from the show's network (user can change), remove.
* Viewing history: mark watched / skipped / unwatched, "watched up to here", history list.
* Channels: create, rename, delete; add, remove, reorder and pause shows; jump a show to a specific episode (manual override).
* Scheduling engine: nightly, weekly (chosen days) and continuous schedules; round-robin, block and fill-to-duration rotation; runtime-based slot times with transition padding; 7-day materialized lineup; tonight's running block never shifts; missed nights replay; skip advances only that show and recalculates; pause/resume.
* Playback hand-off: Android opens the provider's TV app (package names unverified until Phase 5) or shows instructions; Roku always shows instructions (policy). "Did you finish?" after every hand-off; only "Yes" marks an episode watched.
* Home (now, up next, channels, pending confirmation) and two-day guide.
* Android TV app: Home, My Shows (search/add/service/remove), My Channels (create/add show/start time/remove/delete), Schedule.
* Roku app: the same four screens using Roku dialogs and lists; remembers the last profile.
* 39 backend tests, including the spec's three-night example. **TVmaze calls are tested against a recorded-format fake only; the live service is first exercised on the owner's PC.**

## Owner decisions (2026-12-18)

* Phase 1 approved. No existing code; project starts from scratch.
* Devices: several Roku, Android TV and Google TV devices (models to be recorded during device testing). An Xbox in developer mode is also available.
* Subscriptions: Netflix, Prime Video, Paramount+, Disney+, Hulu, ESPN, Apple TV+, YouTube, YouTube TV (possibly more).
* Roku app launching from the home network (ECP) stays out of scope, per Roku policy.
* Backend host: owner's home PC (default). Xbox developer mode assessed in KNOWN-LIMITATIONS.md §Hosting.
* Source control: private GitHub repository `shanelucassal-wq/tvshuffle`.

## Completed (tested by automated tests)

* Backend skeleton: FastAPI, SQLAlchemy 2, Alembic migration `0001`, SQLite (PostgreSQL-compatible types and constraint names).
* Accounts: first-run owner setup, owner sign-in (scrypt hashes, signed HttpOnly SameSite=Strict cookie, login throttling).
* Device pairing: TV requests a 6-character code, owner approves in the admin page, TV collects a one-time bearer token (stored only as a SHA-256 hash). Revocation.
* Profiles: create, rename, delete (last profile protected), optional 4-digit PIN, preferences, account isolation on every request.
* Providers: 11 providers seeded from `backend/app/data/providers.json` with per-platform capabilities (Android TV, Google TV, Roku); declared subscriptions per profile; plain-language capability summaries generated from data.
* Branding endpoint and configurable branding files for all three codebases.
* `shared/openapi.yaml` generated from the backend; CI checks it is current.
* 22 backend tests passing (pairing, auth, isolation, profiles, providers, migrations-match-models).

## Partially completed

* Android TV / Google TV app shell: server address entry, pairing screen, profile picker with PIN, placeholder home with the 8-section navigation. Debug APK builds and its 4 unit tests pass in GitHub Actions. **Installed via adb and paired on the owner's T-Mobile TVision box (Android TV 10, 192.168.12.209) on 2026-12-18**; profile picker works.
* Roku channel shell: same flow (server entry via keyboard dialog, pairing, profiles with PIN pad, placeholder home). **Installed and paired on the owner's office Roku TV, TCL 43S310R (192.168.12.81), on 2026-12-18**, against the backend running on the owner's Windows PC.

## Untested

* A Google TV (Android 12+) device and a second Roku model; PIN entry on both platforms.
* All provider deep links (Phase 5).
* Backend on the owner's Windows PC: **working** via `scripts/run-backend.bat` (Python 3.15, 64-bit) after removing a Windows Firewall block rule for python.exe.

## Known limitations

* See KNOWN-LIMITATIONS.md.

## External dependencies

* Python 3.12+, FastAPI, SQLAlchemy, Alembic, Uvicorn, Pydantic, Jinja2 (all open source).
* Android: AGP 8.7, Kotlin 2.1, Compose for TV (tv-material 1.0), OkHttp, kotlinx.serialization, DataStore.
* Roku: SceneGraph/BrightScript; BrighterScript (CI validation only).
* GitHub Actions (free tier minutes for private repositories).
* Later phases: YouTube Data API v3 + Google OAuth, TMDB, TVmaze (all free for personal use).

## Remaining Phase 1 work

* None. Phase 1 complete.

## Next

* Phase 2: show library (TMDB/TVmaze import), channels, scheduling engine, progression, viewing history, sync.
