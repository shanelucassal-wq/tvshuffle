# TVShuffle API Contracts

**Status:** Draft v1 (Phase 0). To be frozen as `shared/openapi.yaml` at the end of Phase 1 before client screens are built.

* Base path: `/v1`
* JSON, UTF-8, ISO 8601 UTC timestamps; schedule display times are converted on the client using the profile timezone returned by the server.
* Auth: `Authorization: Bearer <device_token>`; profile selected per request with `X-Profile-Id`. The backend validates that the profile belongs to the device's account on every request.
* Errors: `{"error": {"code": "not_found", "message": "...", "details": {}}}` with standard HTTP status.
* Pagination: `?cursor=...&limit=...`, response includes `next_cursor`.
* Versioning: additive changes only within v1; breaking changes require `/v2`.
* Clients send `X-Client: android_tv/1.0.0` or `roku/1.0.0`.

## 1. Pairing and session

| Method | Path | Purpose |
|---|---|---|
| POST | `/devices/pair/start` | TV requests a pairing code. Body: platform, model, app_version. Returns `{pairing_id, code, expires_at, poll_interval_s}` |
| GET | `/devices/pair/{pairing_id}` | TV polls. Returns `pending`, `expired` or `{status: "approved", device_token}` |
| POST | `/devices/pair/approve` | Admin page approves a code (owner session) |
| GET | `/me` | Account, profiles, device |
| DELETE | `/devices/{id}` | Revoke a device |
| GET | `/branding` | Name, tagline, colors, logo URLs |

## 2. Profiles and preferences

| Method | Path |
|---|---|
| GET / POST | `/profiles` |
| PATCH / DELETE | `/profiles/{id}` |
| POST | `/profiles/{id}/unlock` (PIN) |
| GET / PUT | `/profiles/{id}/preferences` |

## 3. Home

`GET /home` returns everything the Home screen needs in one call:

```json
{
  "now": {"slot_id": "...", "title": "Chicago Fire", "subtitle": "S3E7 · Bad for the Soul",
          "channel": "My Evening Channel", "starts_at": "...", "plan": {"type": "manual"}},
  "up_next": [ /* 5 slots */ ],
  "continue_watching": [ /* items with resume_progress or partial outcome */ ],
  "new_youtube": [ /* up to 10 videos */ ],
  "channels": [ {"id": "...", "name": "My Evening Channel", "next_start": "..."} ],
  "pending_confirmation": {"session_id": "...", "title": "Chicago Med S2E4"} 
}
```

`pending_confirmation` is non null when a handoff session has no outcome yet; clients show the "Did you finish?" prompt first.

## 4. Library (My Shows)

| Method | Path | Notes |
|---|---|---|
| GET | `/catalog/search?q=` | Searches TMDB/TVmaze through the backend; returns show candidates with providers available in the profile's region |
| GET | `/library` | My Shows with next episode per show |
| POST | `/library` | `{show_external: {source: "tmdb", id: 1234}, preferred_provider: "peacock", chronology_mode: "broadcast"}` imports the show and adds it |
| PATCH | `/library/{entry_id}` | Pause, change provider, change mode |
| DELETE | `/library/{entry_id}` | Remove (history kept) |
| GET | `/shows/{id}` | Show with seasons |
| GET | `/shows/{id}/episodes?season=` | Episodes with watched status for the profile |
| POST | `/episodes/{id}/provider-link` | Owner adds a manual provider episode ID |

## 5. Channels

| Method | Path |
|---|---|
| GET / POST | `/channels` |
| GET / PATCH / DELETE | `/channels/{id}` |
| POST | `/channels/{id}/items` `{source_type, source_id, chronology_mode, weight}` |
| PATCH / DELETE | `/channels/{id}/items/{item_id}` |
| PUT | `/channels/{id}/items/order` `{item_ids: [...]}` |
| POST | `/channels/{id}/items/{item_id}/cursor` `{episode_id}` jump to a specific episode |

## 6. Schedules

| Method | Path | Notes |
|---|---|---|
| GET / POST | `/channels/{id}/schedules` | |
| PATCH / DELETE | `/schedules/{id}` | |
| POST | `/schedules/{id}/pause` `{until}` and `/resume` | |
| POST | `/schedules/{id}/overrides` | skip_day, replace_item, pin_item, shift_time |
| GET | `/guide?from=&to=` | Materialized slots across all channels for the profile (guide grid) |
| POST | `/slots/{id}/skip` | Advances the cursor, regenerates the future |

Slot shape:

```json
{
  "id": "slot_...",
  "channel_id": "...",
  "starts_at": "2026-12-18T01:00:00Z",
  "ends_at_estimated": "2026-12-18T01:43:00Z",
  "item": {"type": "episode", "id": "...", "show": "Survivor", "season": 1, "episode": 2,
           "title": "...", "runtime_minutes": 43, "provider": "paramount_plus"},
  "state": "planned",
  "order_confidence": "confirmed",
  "generation": 14
}
```

## 7. Playback

### Resolve

`GET /playback/resolve?item_type=episode&item_id=...&platform=roku`

```json
{
  "plans": [
    {"type": "manual",
     "instructions": {"app": "Peacock", "show": "Chicago Fire", "season": 3, "episode": 7,
                      "text": "Open Peacock, search Chicago Fire, play Season 3 Episode 7."}}
  ],
  "capability_summary": "Peacock on Roku: TVShuffle can't open Peacock or see your progress. Mark it watched when you're done."
}
```

On Android TV the plans list is ordered best first, for example `deep_link` (unverified) then `open_app` then `manual`. The client tries them in order.

Plan payloads:
* `in_app`: `{player: "youtube_iframe", video_id, start_seconds}`
* `deep_link`: `{android_intent: {action, data, package, extras}}`
* `open_app`: `{android_package}`
* `manual`: `{instructions}`

### Sessions and events

| Method | Path | Body |
|---|---|---|
| POST | `/playback/sessions` | `{item_type, item_id, slot_id, plan_type}` returns `session_id` |
| POST | `/playback/sessions/{id}/events` | `{events: [{type: "progress", position_s, duration_s, at}, {type: "state", state: "ended", at}]}` batched; only from in app players |
| POST | `/playback/sessions/{id}/outcome` | `{outcome: "completed" | "partial" | "abandoned"}` from user confirmation |

Event ingestion is idempotent (`event_id` per event) so offline queues can retry safely.

## 8. History

| Method | Path |
|---|---|
| GET | `/history?from=&to=` |
| POST | `/history/mark` `{item_type, item_id, status: "completed" | "skipped" | "unwatched"}` |
| GET | `/progress/{item_type}/{item_id}` |

## 9. Franchises and chronology

| Method | Path |
|---|---|
| GET | `/franchises` |
| GET | `/franchises/{id}` (shows, orderings, crossover events) |
| GET | `/orderings/{id}/entries?from_position=&limit=` |
| POST | `/orderings/{id}/corrections` `{episode_id, new_position, reason}` |
| POST | `/franchises/{id}/import` (admin, CSV of ordering entries with source and confidence) |

## 10. YouTube

| Method | Path | Notes |
|---|---|---|
| POST | `/youtube/connect/start` | Starts Google device flow; returns `{verification_url, user_code, poll_id}` for the TV to display |
| GET | `/youtube/connect/{poll_id}` | Polls until connected |
| DELETE | `/youtube/connection` | Revokes token and deletes it |
| GET | `/youtube/subscriptions` | Subscribed channels with included flag |
| PATCH | `/youtube/subscriptions/{id}` | include, priority, max_videos, exclude_shorts |
| GET / PUT | `/youtube/rules` | |
| GET | `/youtube/queue` | |
| POST | `/youtube/queue` `{yt_video_id}` / PATCH `/youtube/queue/{id}` `{state: "excluded"}` | |
| POST | `/youtube/sync` | Manual refresh (rate limited) |

## 11. Providers

| Method | Path |
|---|---|
| GET | `/providers?platform=android_tv` capability matrix for display in Settings |
| GET / PUT | `/profiles/{id}/providers` declared subscriptions |

## 12. Sync model

* Clients cache `/home` and `/guide` for today. On reconnect they POST queued events first, then refetch.
* Every mutable resource carries `updated_at`; history uses last writer wins per (profile, item) with the losing write recorded in `sync_conflicts`.
* Optional lightweight change feed: `GET /changes?since=<token>` returns changed resource IDs so clients refresh only what changed. Polled every 60 s while the app is foregrounded.
