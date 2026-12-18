# TVShuffle Architecture

**Status:** Proposal (Phase 0). Not implemented.

## 1. Principles

* The backend is the only place programming logic lives. TV apps render and report; they never decide what plays next.
* Capabilities are data. Every provider declares, per platform, what it can actually do. No client hardcodes "Netflix supports X".
* Every item is always playable somehow: in app, deep link, open app, or manual instructions. The client is told which, and shows the user.
* Nothing is reported as watched unless a player reported it or the user confirmed it.
* Branding (name, logo, colors, tagline) is configuration in one place per project.

## 2. System overview

```
                 +---------------------------------------------+
                 |              TVShuffle Backend              |
                 |  FastAPI  |  SQLAlchemy  |  SQLite -> PG    |
                 |                                             |
                 |  +-----------+   +------------------------+ |
                 |  | Accounts, |   |  Programming Engine    | |
                 |  | Profiles, |   |  * progression         | |
                 |  | Devices   |   |  * scheduling          | |
                 |  +-----------+   |  * chronology resolver | |
                 |                  +------------------------+ |
                 |  +-----------+   +------------------------+ |
                 |  | Library & |   |  Provider Adapters     | |
                 |  | Metadata  |   |  (capabilities as data)| |
                 |  | importers |   +------------------------+ |
                 |  +-----------+   +------------------------+ |
                 |                  |  YouTube Sync Worker   | |
                 |                  +------------------------+ |
                 |  Admin web page (pairing, editing, chronology)|
                 +----------------------+----------------------+
                         REST/JSON over HTTPS (LAN first)
            +-------------------+-------------------+
            |                                       |
   +--------v---------+                   +---------v--------+
   | Android TV app   |                   |   Roku app       |
   | Kotlin, Compose  |                   | SceneGraph +     |
   | for TV, Room,    |                   | BrightScript     |
   | WorkManager,     |                   | registry cache   |
   | YouTube IFrame   |                   |                  |
   | in WebView       |                   |                  |
   +------------------+                   +------------------+
```

External services (all free for personal use): YouTube Data API v3, Google OAuth device flow, TMDB API, TVmaze API.

## 3. Backend modules

| Module | Responsibility |
|---|---|
| `auth` | Accounts, profiles, device pairing codes, device tokens, profile PINs |
| `library` | Shows, seasons, episodes, external IDs, provider availability |
| `importers` | TMDB and TVmaze importers; manual entry; CSV import for chronology lists |
| `chronology` | Orderings (broadcast, story, franchise), crossover events, dependencies, confidence |
| `engine` | Progression cursors, schedule generation, "up next", recalculation |
| `providers` | Adapter registry, capability matrix per provider and platform, link templates |
| `youtube` | OAuth tokens, subscription sync, upload discovery, queue rules |
| `history` | Playback sessions, viewing events, resume positions, conflict log |
| `admin_web` | Small server rendered pages for things that are painful on a remote: pairing approval, bulk editing, chronology correction |

Background jobs run inside the backend process (APScheduler or a simple asyncio loop) to avoid extra infrastructure: YouTube sync, metadata refresh, schedule materialization.

## 4. Programming engine

### 4.1 Concepts

* **Source**: something that yields an ordered stream of playable items. Kinds: `show` (one show, one ordering), `franchise` (several shows merged by a franchise ordering), `youtube_channel`, `youtube_playlist`, `youtube_manual_queue`.
* **Ordering**: a named sequence of episodes. Every show has a `broadcast` ordering generated from air dates. Story and franchise orderings come from curated data.
* **Cursor**: per profile, per channel item, the position in its source's ordering. Shows advance independently (as in the spec's Night 1, 2, 3 example).
* **Channel**: an ordered list of channel items plus a rotation rule.
* **Schedule**: when a channel runs (nightly at 20:00, weekdays only, continuous, etc.).
* **Slot**: one materialized entry in the timeline: a time, a channel item, and the resolved episode or video.

### 4.2 Rotation rules (pluggable)

* `round_robin` : one item from each source in order, repeat (the spec example).
* `block` : N episodes of source A, then N of B.
* `weighted` : sources appear in proportion to weights.
* `fill_to_duration` : keep pulling until the block length is filled, using known runtimes plus configurable transition padding.
* `youtube_mix` : insert up to K YouTube videos between TV items according to YouTube rules.

### 4.3 Logical time

The engine maintains a **logical schedule** independent of whether playback can be automated. Slots are materialized for a rolling window (default 7 days) and recomputed when:

* an item is completed, skipped or marked "not finished",
* the user reorders, pauses or removes a show,
* a manual override is placed,
* a schedule's times change,
* new YouTube uploads arrive that qualify.

Past slots are immutable history. Future slots are disposable and regenerated deterministically from cursors and rules, so Android and Roku always see the same lineup.

### 4.4 Chronology resolver

Given a source with `mode = broadcast | story | franchise`:

1. Load the ordering for that mode. If none exists for story or franchise, fall back to broadcast and flag the source as "estimated order".
2. Expand crossover events: if the next item is part N of a crossover event, all earlier parts must be completed first, and the following parts are pulled in next even if they belong to another show in the channel.
3. Respect dependencies (`episode A requires episode B`) and never skip a required crossover part unless the user explicitly overrides.

## 5. Provider adapter model

Each adapter is a Python class plus a data record. The class handles anything dynamic (for YouTube: API calls). The data record declares capabilities per platform:

```json
{
  "provider": "netflix",
  "platform": "android_tv",
  "show_discovery": "none",
  "episode_identification": "none",
  "availability": "via_tmdb_justwatch",
  "deep_link": "show_level_unverified",
  "direct_playback": false,
  "playback_status": false,
  "resume_position": false,
  "auto_transition": false,
  "auto_return": false,
  "verified_on_device": null,
  "notes": "Link template stored in provider_link_templates; verify on owner's device."
}
```

The client asks `GET /v1/playback/resolve?item=...&platform=roku` and receives a **playback plan**:

| Plan type | Meaning | Example |
|---|---|---|
| `in_app` | TVShuffle plays it and reports progress | YouTube on Android TV |
| `deep_link` | Launch provider at the item | Verified Android TV links |
| `open_app` | Launch provider at its home screen | Android TV, provider without verified links |
| `manual` | Show instructions: which app, which show, season, episode | All paid providers on Roku |

After any non `in_app` plan, the client shows the completion prompt the next time TVShuffle regains focus.

## 6. Client architecture

### 6.1 Android TV and Google TV

* Kotlin, Jetpack Compose for TV (androidx.tv), single activity.
* MVVM with a repository layer; Retrofit or Ktor client generated from the OpenAPI contract.
* Room caches profiles, today's slots, and pending events for offline use; WorkManager flushes queued events.
* YouTube playback through the IFrame Player API in a WebView (the android-youtube-player library is a maintained wrapper); state and position events are reported to the backend.
* Provider launch through `startActivity` with an intent built from the backend's playback plan; `ActivityNotFoundException` falls back to the next plan.
* `onResume` checks for an open handoff session and shows "Did you finish Chicago Med S2E4?".

### 6.2 Roku

* SceneGraph XML components with BrightScript; Task nodes for network calls.
* Same screens as Android, using Roku design conventions.
* Registry stores the device token and a small cache of today's lineup.
* No ECP, no attempt to launch other channels. Manual plans render as a clear instruction card.
* On launch and on `roInputEvent`, the app refreshes state and shows any pending completion prompt.

## 7. Authentication and device pairing

* The owner account is created once in the admin web page.
* A TV app on first launch requests a pairing code (`POST /v1/devices/pair/start`), shows a 6 character code, and polls.
* The owner approves it in the admin page; the TV receives a long lived device token stored in Room or the Roku registry.
* Profiles live under the account; optional 4 digit profile PIN.
* YouTube uses Google's OAuth device flow; the TV shows Google's code and URL, the backend stores the refresh token encrypted. The TV never sees the refresh token.
* No streaming service credentials are ever requested or stored.

## 8. Deployment

| Stage | Where the backend runs |
|---|---|
| Phase 1 to 7 | Owner's Windows PC on the home LAN, as a background service; TVs reach it by LAN IP; self signed TLS or HTTP on LAN only, owner's choice |
| Optional | Free tier cloud host for access away from home (requires owner approval) |
| Phase 8 | Managed PostgreSQL and hosting, sized from real usage |

## 9. Shared module

`shared/` contains:

* `openapi.yaml` : the contract (generated from FastAPI and committed, then diffed in CI).
* `models/` : JSON Schemas for all payloads.
* `fixtures/` : sample responses used by both client test suites.
* `rules/` : documentation of rotation rules and chronology semantics.

## 10. Branding

* Backend: `branding.json` (name, tagline, colors, logo URLs) served at `GET /v1/branding`.
* Android: `branding` resource set, product flavor ready.
* Roku: `manifest` title and `images/` folder generated from the same values by a script in `scripts/`.
