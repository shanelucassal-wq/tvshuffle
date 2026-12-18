# TVShuffle: Phase 0 Report

**Status:** Phase 0 complete, awaiting owner approval before Phase 1.
**Date:** 2026-12-17
**Scope:** Research and architecture only. No implementation, no purchases, no accounts created.

This is the summary document for the owner. Detail lives in the companion files:

| Topic | File |
|---|---|
| Architecture | ARCHITECTURE.md |
| Database schema | DATABASE-SCHEMA.md |
| API contracts | API-CONTRACTS.md |
| Provider and platform capability research | PROVIDER-CAPABILITIES.md |
| Known limitations | KNOWN-LIMITATIONS.md |
| Milestones, sequence, dev environment | DEVELOPMENT-PLAN.md |
| Test plan | TEST-PLAN.md |
| Current status | PROJECT-STATUS.md |

---

## 1. Repository assessment

* No existing TVShuffle repository was available to inspect. The owner's Windows PC (desktop-li3bdks) is linked, but no project folder has been connected to this session.
* The project is therefore treated as greenfield. The proposed layout from the specification (backend, android-tv, roku, shared, docs, scripts) is adopted unchanged.
* **Action for owner:** if earlier TVShuffle code exists, connect that folder so it can be assessed before Phase 1.

## 2. The headline findings (read these first)

These change what TVShuffle can be, so they are stated plainly up front.

1. **No mainstream streaming service offers a public API for catalog, episode IDs, playback status or resume position.** Netflix, Prime Video, Disney+, Hulu, Apple TV+, Paramount+, Peacock and Max must all be treated as "launch only, no feedback". TVShuffle cannot know automatically that you finished an episode on those services. Watched state for them must be confirmed by the user (one button press) or inferred conservatively.
2. **Roku forbids a Roku app from launching other Roku apps.** Roku's current External Control Protocol documentation states that apps may no longer include code designed to issue any ECP command, and that ECP commands may not be sent from third party platforms such as mobile apps. ECP is the only mechanism for launching another channel with a content ID. On Roku, TVShuffle can be the guide, scheduler and tracker, but **it cannot open Netflix, YouTube or any other channel for you**. The user presses Home and opens the app themselves, guided by TVShuffle.
3. **YouTube cannot play inside the TVShuffle Roku app.** Roku has no WebView, and YouTube playback outside YouTube's own player is not permitted without a special agreement. On Roku, YouTube items are scheduled and tracked in TVShuffle, but watched in the YouTube channel.
4. **Android TV and Google TV are much more capable.** An Android app may start another app's activity with a deep link and does not need special package visibility declarations to do so. YouTube can play inside TVShuffle through the official IFrame Player API in a WebView, which gives real playback state and position. This is the platform where TVShuffle can feel like a real TV channel.
5. **YouTube watch history is not available through the API.** Since 2016 the watch history and watch later playlists return empty lists. TVShuffle tracks "watched" only for videos played or confirmed through TVShuffle itself.
6. **Episode level deep links to paid services are the weakest link.** Even on Android TV, opening a specific episode requires knowing that service's internal ID. Free metadata sources (TMDB, TVmaze) do not supply those IDs. Show level links are feasible; episode level links will often need manual entry or will fall back to opening the show page.
7. **Story chronology has no API anywhere.** The Franchise Chronology Engine is achievable, but its data must be curated (seeded by hand or imported from community lists) and stored with source and confidence, exactly as the specification already anticipates.

None of these is fatal to the product vision. They mean TVShuffle is best described as **a personal TV network planner and tracker that plays YouTube natively on Android TV and hands off to streaming apps where the platform allows**. The specification's own rule ("the user should always know what TVShuffle can and cannot automate") becomes the central UX principle.

## 3. Feasibility assessments

### 3.1 Android TV and Google TV: **Feasible, recommended lead platform**

| Capability | Verdict |
|---|---|
| Native app in Kotlin with Compose for TV | Yes |
| Remote navigation, profiles, channels, schedules | Yes, all in TVShuffle's control |
| Launch a provider app | Yes, via startActivity with the provider's deep link; handle ActivityNotFoundException if absent |
| Open a specific episode | Partial: only where the provider's URL format and episode ID are known; must be verified per provider on real hardware |
| Know when the provider episode ended | No |
| Return automatically to TVShuffle | No; user presses Back or Home. TVShuffle resumes on its next screen with a "Did you finish?" prompt |
| YouTube playback inside TVShuffle | Yes, IFrame Player API in a WebView, with play state and position events |
| YouTube handoff to the YouTube TV app instead | Yes, intent to package com.google.android.youtube.tv (option for users who prefer it) |

### 3.2 Roku: **Feasible as a guide and tracker; not feasible as a launcher**

| Capability | Verdict |
|---|---|
| Native SceneGraph/BrightScript app | Yes |
| Remote navigation, profiles, channels, schedules | Yes |
| Shared state with Android via the backend | Yes, HTTPS from the Roku app |
| Launch Netflix, YouTube or any other channel | **No.** Prohibited by Roku policy for apps |
| Play YouTube inside TVShuffle | **No** |
| Play the owner's own media files | Yes (out of scope, noted for the future) |
| Know what the user watched elsewhere | No |

Roku experience: TVShuffle shows "Up next: Chicago Fire S3E7 on Peacock", the user opens Peacock, then returns and presses "Watched" (or "Not finished"). Progress syncs to Android TV instantly.

**Owner decision (not recommended, documented for completeness):** a computer or phone on the home network could send ECP launch commands to the Roku. That technically works today on many Roku models but contradicts Roku's published rule against third party platforms sending ECP, and newer firmware defaults "Control by mobile apps" to a Limited mode. It must never be part of a commercial product. Default: not built.

### 3.3 YouTube: **Feasible, with three constraints**

* Official OAuth for TVs and limited input devices exists and supports the youtube.readonly scope, so sign in can happen on the TV with a code entered on a phone.
* Subscriptions and new uploads are cheap to read (1 quota unit per call via subscriptions.list and playlistItems.list on each channel's uploads playlist). search.list must be avoided; it is expensive or separately capped.
* Default quota is 10,000 units per day per Google Cloud project, which is plenty for one household polling a few dozen channels several times a day.
* Constraints: no watch history from YouTube; Shorts are not flagged in the API (a duration based filter is a heuristic, labeled as such); playback must use YouTube's own player with its ads untouched.

### 3.4 Streaming providers

See PROVIDER-CAPABILITIES.md for the full matrix. Summary: every paid provider is "deep link where verified, otherwise manual". YouTube TV is treated as launch only; no DVR or guide API was found.

## 4. Architecture in one paragraph

One FastAPI backend (Python, SQLAlchemy, SQLite now, PostgreSQL compatible) is the single source of truth for accounts, profiles, libraries, chronology, channels, schedules and history. A **programming engine** inside the backend computes schedules and "what plays next". The Android TV and Roku apps are thin clients that render state from the backend and report events back. Each provider is an **adapter** that declares its capabilities as data, per platform, so the clients ask the backend "how do I play this here?" and get back one of: play in app, deep link, open app only, or manual instructions. Full detail in ARCHITECTURE.md.

## 5. Risk register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Users expect automatic playback of Netflix and others; reality is handoff or manual | Certain | High | Make capability visible in the UI on every item; design the "Did you finish?" flow to be one press |
| R2 | Roku policy blocks app launching | Certain (already the case) | High | Roku positioned as guide and tracker; Android TV as the full experience |
| R3 | Provider deep link formats are unofficial and change without notice | High | Medium | Store link templates as data, not code; verify on device; fall back to "open app" then "manual" |
| R4 | Episode IDs for paid services unavailable from free sources | High | Medium | Show level links by default; optional manual episode link entry; never guess |
| R5 | YouTube API terms, quota or policy changes | Medium | Medium | Quota budget per sync; cache aggressively; keep YouTube behind an adapter |
| R6 | Google app verification for OAuth scopes if ever distributed beyond the owner | Medium | Medium | Personal use runs in "testing" mode with the owner as test user; revisit in Phase 8 |
| R7 | TMDB and JustWatch data licensing is non commercial only | Certain | High for commercialization, low for personal use | Attribute TMDB and JustWatch; budget for commercial licenses in Phase 8 |
| R8 | Story chronology data is curated and can be wrong | High | Medium | Source and confidence on every ordering row; manual correction tools; "estimated" badges |
| R9 | Backend availability: TVs need the backend to be reachable | Medium | High | Clients cache today's schedule; start with backend on the owner's PC on the LAN; optional free cloud tier later |
| R10 | Building two native TV apps plus backend is a large scope for one owner | High | High | Contracts first, thin clients, Android first for features, Roku follows with same screens |
| R11 | Roku has no emulator; testing requires a physical Roku in developer mode | Certain | Low | Owner's Roku used for sideloading; free |
| R12 | Trademark conflict with the name TVShuffle | Unknown | Medium | Branding kept in configuration; clearance before any public release |
| R13 | Watched state drift between devices when offline | Medium | Low | Event log with timestamps; last write wins per episode with conflict log |

## 6. Estimated ongoing operating costs

| Item | Personal use | Notes |
|---|---|---|
| Backend hosting | $0 | Runs on the owner's PC on the home network. A free tier cloud host is optional later; free tier terms change and must be rechecked before use |
| Database | $0 | SQLite file |
| YouTube Data API | $0 | Within default free quota |
| TMDB API | $0 | Free for non commercial use with attribution |
| TVmaze API | $0 | Free, CC BY-SA attribution |
| Roku developer account and sideloading | $0 | Developer mode on the owner's Roku |
| Android sideloading to the owner's Google TV | $0 | ADB over network; no Play Store listing needed |
| Google Play developer account | Not needed for personal use | One time registration fee applies only if publishing; verify the current fee at that time |
| Domain name and TLS | $0 now | Only needed for remote access or commercial release |
| **Total for personal phase** | **$0** | No paid dependencies proposed |

Commercial phase costs (hosting at scale, commercial TMDB or JustWatch licensing, legal review, app store fees) are deliberately deferred to Phase 8.

## 7. Recommended implementation sequence

1. **Phase 1:** backend skeleton, schema, contracts, device pairing, profiles; empty Android and Roku shells that pair and display the profile list.
2. **Phase 2:** programming engine with manual and TMDB/TVmaze show import, channels, schedules, history; Android screens; Roku screens immediately after using the same contracts.
3. **Phase 3:** YouTube (OAuth on TV, subscriptions, uploads, queues, in app playback on Android, handoff guidance on Roku).
4. **Phase 4:** franchise chronology with the Chicago franchise as the first curated dataset.
5. **Phase 5:** provider adapters verified one by one on the owner's real devices.
6. **Phases 6 to 8** as in the specification.

The order differs from the spec in one way: provider work is spread thinly from Phase 2 (every item already carries a capability and a manual fallback) rather than saved entirely for Phase 5, so the product is usable early.

## 8. Decisions needed from the owner

1. **Approve Phase 1** to begin.
2. **Which devices do you own?** Model names for each Google TV, Android TV and Roku. This determines which provider links get tested first.
3. **Which streaming services do you subscribe to?** Testing will cover those only.
4. **Backend location:** run on your Windows PC at home (recommended to start, $0) or a free cloud tier.
5. **Roku launching via the home network (Section 3.2):** confirm it stays out of scope.
6. **Existing code:** connect the folder if any exists.
