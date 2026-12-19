# TVShuffle Provider and Platform Capabilities

**Status:** Phase 0 research, 2026-12-17. Nothing here has been tested on the owner's devices yet. Every "unverified" entry must be tested before it is shown to users as working.

Legend: **Yes** documented and supported · **Partial** works in a limited form · **Unverified** believed to work from community reports, must be tested · **No** not available · **Policy no** technically possible but prohibited by platform or provider rules.

## 1. Platform level findings

### 1.1 Roku

* Deep linking on Roku is a partner feature: a launch request carries a `contentId` and `mediaType`, and each app interprets its own IDs. The IDs are private to each partner app.
* The only mechanism for launching another app with a content ID is the External Control Protocol (ECP), an HTTP API on port 8060.
* Roku's ECP documentation states that apps may no longer include code designed to issue any type of ECP command, and that ECP commands may not be sent from third party platforms such as mobile applications.
* Newer firmware adds a "Control by mobile apps" setting; community reports indicate it now defaults to Limited, where key presses are refused (app launch still worked in those reports).
* Consequence: **a TVShuffle Roku app cannot launch other Roku apps.** All paid providers and YouTube are `manual` on Roku.
* Roku has no WebView and no sanctioned way to play YouTube inside a third party app.
* Sources: developer.roku.com/dev/docs/external-control-api, developer.roku.com/dev/docs/implementing-deep-linking.

### 1.2 Android TV and Google TV

* Starting another app's activity with `startActivity()` does not require package visibility declarations; the recommended approach is to send the intent and handle `ActivityNotFoundException`.
* Deep link URLs for providers are mostly unofficial (no provider publishes a third party launch contract). Community collected formats exist (for example Netflix accepts `https://www.netflix.com/title/...` style links) and must be verified per device.
* No provider returns playback status or results to the calling app.
* YouTube: the old YouTube Android Player SDK is fully deprecated; Google directs developers to the IFrame Player API, which runs in a WebView and works on Android TV. The YouTube TV app package `com.google.android.youtube.tv` also accepts `vnd.youtube:<videoId>` intents.
* Sources: developer.android.com/training/package-visibility/use-cases, developers.google.com/youtube/android/player.

### 1.3 YouTube Data API

* OAuth 2.0 for TVs and limited input devices is supported for the YouTube Data API, including the `youtube.readonly` scope.
* Default quota 10,000 units per day per project. `subscriptions.list`, `playlistItems.list`, `channels.list`, `videos.list` cost 1 unit each. `search.list` is expensive (100 units in the v3 table; newer documentation describes a separate cap of 100 calls per day). TVShuffle never uses search.list for sync.
* Watch history and Watch Later playlists return empty lists through the API (since September 2016).
* No Shorts flag in the API. TVShuffle uses a duration based heuristic and labels it as such.
* Sources: developers.google.com/youtube/v3/determine_quota_cost, developers.google.com/youtube/v3/revision_history, developers.google.com/youtube/v3/guides/auth/devices.

### 1.4 Metadata sources

| Source | Provides | Terms |
|---|---|---|
| TMDB API | Shows, seasons, episodes, air dates, images, external IDs, "where to watch" providers by region | Free for non commercial use with TMDB attribution; watch provider data requires JustWatch attribution |
| TVmaze API | Shows, episodes, air dates, airstamps, network info | Free; CC BY-SA attribution (verify at implementation) |
| JustWatch Partner API | Availability plus provider deep links | Commercial partnership; not used in the personal phase |

No source provides story chronology or crossover structure. Those are curated data.

## 2. Provider capability matrix

Columns per spec: discovery · episode ID · availability · deep link · direct playback · playback status · resume · auto transition · auto return.

### 2.1 Android TV and Google TV

| Provider | Discovery | Episode ID | Availability | Deep link | Direct play | Status | Resume | Auto next | Auto return |
|---|---|---|---|---|---|---|---|---|---|
| YouTube | Yes (API) | Yes | Yes | Yes (intent to YouTube app) | **Yes (IFrame in TVShuffle)** | Yes, in app | Yes, in app | Yes, in app | Yes, in app |
| Netflix | No | No (via TMDB metadata only) | Partial (TMDB/JustWatch) | Unverified, show level | No | No | No | No | No |
| Prime Video | No | No | Partial | Unverified | No | No | No | No | No |
| Disney+ | No | No | Partial | Unverified | No | No | No | No | No |
| Hulu | No | No | Partial | Unverified | No | No | No | No | No |
| Apple TV+ | No | No | Partial | Unverified | No | No | No | No | No |
| Paramount+ | No | No | Partial | Unverified (community list includes a paramountplus.com URL) | No | No | No | No | No |
| Peacock | No | No | Partial | Unverified | No | No | No | No | No |
| Max | No | No | Partial | Unverified | No | No | No | No | No |
| YouTube TV | No | No | No | Open app only (unverified for content links) | No | No | No | No | No |

"Episode ID: No" means TVShuffle can identify the episode itself (via TMDB/TVmaze), but cannot map it to the provider's internal episode ID without manual entry.

### 2.2 Roku

| Provider | Discovery | Episode ID | Availability | Deep link | Direct play | Status | Resume | Auto next | Auto return |
|---|---|---|---|---|---|---|---|---|---|
| YouTube | Yes (API, via backend) | Yes | Yes | **Policy no** | **No** | No | No | No | No |
| All paid providers | No | No | Partial | **Policy no** | No | No | No | No | No |
| YouTube TV | No | No | No | **Policy no** | No | No | No | No | No |

Every Roku item resolves to a `manual` plan with clear instructions.

## 2a. Service links (backend 0.5.0, 2026-12-18)

The owner pastes a show's (and optionally the next episode's) web address on the admin page (`/admin/roku-links`).
TVShuffle reads the service's ID from it (`app/services/service_links.py`; the ID can be overridden).

* **Roku:** the PC sends `launch/{app}?contentId=<id>&mediaType=episode` (episode link) or `mediaType=series`
  (show link; Roku says the app then picks the episode from its own bookmarks). No link: plain app launch.
  Roku requires certified apps to accept deep links, but each app picks its own ID format, so the web-address ID is
  a best guess until tested.
* **Android TV / Google TV:** `/playback/resolve` puts a `deep_link` plan (the saved address, opened in the
  service's package) before the existing `open_app` plan. Apps older than 0.3.7 ignore it. No link saved: plans
  are unchanged.
* **YouTube on Roku:** `mediaType=live` (as documented by Home Assistant) replaces `shortFormVideo`.

* **Peacock on Android (0.6.3):** Peacock's Android app only opens `https://www.peacocktv.com/deeplink?deeplinkData=...`
  (no custom scheme, no filter for /watch/ pages), per Channels DVR community reports. Episode links are rewritten to
  that form with `action: PLAY` and the episode page's trailing ID as `pvid`. Some reports say the TV app blocks
  outside links entirely; unverified. Peacock on Roku: no public contentId format found.

* **Prime Video on Roku (0.6.4):** ASIN (B + 9 characters, from amazon.com/gp/video/detail/...) with `mediaType=movie`
  for every title, per jacob-meacham/roku-deeplink-spec (not device-verified there). Prime may then show its profile picker.

Device results are recorded on the admin page ("Test results"). Results so far:

| Service | Roku: episode link | Roku: show link | Android: link |
|---|---|---|---|
| (none yet: awaiting tests on the owner's TVs) | | | |

## 3. Verification procedure (Phase 5)

For each provider the owner subscribes to, on each owned Android TV or Google TV device:

1. Confirm the provider app package name on the device.
2. Try the app level launch; record result.
3. Try the stored show level link template with a known show; record result.
4. Try an episode level link if a template exists; record whether it lands on the episode, the show, or the home screen.
5. Record device model, OS version, app version, date. Set `verified_on_device_at` only after a pass.
6. Re run the checks after major provider app updates (links break silently).

## 4. What TVShuffle will tell the user

Every item card shows one of these, generated from the matrix:

* "Plays here" (YouTube on Android TV)
* "Opens in Netflix at this show" (verified deep link)
* "Opens Netflix, then pick the episode" (open app)
* "Watch in Peacock: Season 3, Episode 7" (manual)

And after any handoff: "Did you finish it?" with Watched, Not finished, Skip.
