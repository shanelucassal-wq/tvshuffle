# TVShuffle Database Schema

**Status:** Proposal (Phase 0). SQLite for development; every type and constraint chosen to migrate cleanly to PostgreSQL. Migrations via Alembic.

Conventions:
* Primary keys are UUIDv7 strings (`id TEXT`), sortable by time, safe across databases.
* All tables have `created_at` and `updated_at` (UTC).
* Enums stored as TEXT with CHECK constraints (portable).
* Soft delete (`deleted_at`) on user content; hard delete on account deletion.

## 1. Accounts and devices

**users**: id, email, display_name, password_hash (TVShuffle account only), is_owner

**profiles**: id, user_id, name, avatar, pin_hash (nullable), is_kids, timezone

**devices**: id, user_id, platform (`android_tv`, `google_tv`, `roku`, `web`), model, os_version, app_version, token_hash, last_seen_at, revoked_at

**pairing_codes**: id, code, device_info_json, expires_at, approved_device_id (nullable)

**user_preferences**: id, profile_id, key, value_json (UNIQUE profile_id + key)

## 2. Providers

**providers**: id, slug (`netflix`, `youtube`, `youtube_tv`, ...), name, kind (`subscription_streaming`, `youtube`, `live_tv`, `local`)

**provider_capabilities**: id, provider_id, platform, show_discovery, episode_identification, availability, deep_link, direct_playback, playback_status, resume_position, auto_transition, auto_return, verified_on_device_at, verified_device_model, source_url, notes
UNIQUE (provider_id, platform)

**provider_link_templates**: id, provider_id, platform, level (`app`, `show`, `episode`), template (for example an Android intent URI with `{provider_show_id}`), package_name, status (`unverified`, `verified`, `broken`), verified_at

**provider_accounts**: id, profile_id, provider_id, connection_type (`declared` = user says they subscribe, `oauth` = YouTube), oauth_token_ref (pointer to encrypted secret, never the token in plain text), connected_at, disconnected_at

## 3. Library

**shows**: id, title, sort_title, year_start, year_end, status, overview, poster_url, tmdb_id, tvmaze_id, imdb_id, tvdb_id, metadata_source, metadata_refreshed_at

**seasons**: id, show_id, season_number, name, air_date

**episodes**: id, show_id, season_id, season_number, episode_number, absolute_number, title, overview, runtime_minutes, original_air_date, release_date, tmdb_id, tvmaze_id, imdb_id, is_special

**show_availability**: id, show_id, provider_id, region, source (`tmdb_justwatch`, `manual`), provider_show_id (nullable), checked_at

**episode_provider_ids**: id, episode_id, provider_id, provider_episode_id, source (`manual`, `import`), confidence

**library_entries** (My Shows, per profile): id, profile_id, show_id, preferred_provider_id, chronology_mode (`broadcast`, `story`, `franchise`), status (`active`, `paused`, `removed`)

## 4. Chronology

**franchises**: id, name, description

**franchise_memberships**: id, franchise_id, show_id, role (`core`, `spinoff`, `related`) (UNIQUE franchise_id + show_id)

**orderings**: id, scope_type (`show`, `franchise`), scope_id, kind (`broadcast`, `story`, `franchise`), name, version, is_default, source_description, created_by (`system`, `import`, `user`)

**ordering_entries**: id, ordering_id, position (REAL, so items can be inserted between), episode_id, confidence (`confirmed`, `likely`, `estimated`), source_ref, note
UNIQUE (ordering_id, episode_id)

**crossover_events**: id, franchise_id (nullable), name, description, confidence, source_ref

**crossover_parts**: id, crossover_event_id, episode_id, part_number, is_required
An episode may belong to several crossover events and several franchises.

**episode_dependencies**: id, episode_id, requires_episode_id, kind (`hard`, `soft`), source_ref

**chronology_corrections**: id, profile_id (nullable for global), ordering_id, episode_id, old_position, new_position, reason, created_at

## 5. Channels and schedules

**channels**: id, profile_id, name, description, rotation_rule (`round_robin`, `block`, `weighted`, `fill_to_duration`), rotation_params_json, status

**channel_items**: id, channel_id, position, source_type (`show`, `franchise`, `youtube_channel`, `youtube_playlist`, `youtube_queue`), source_id, chronology_mode, weight, block_size, status (`active`, `paused`), progression_rule_json

**cursors**: id, profile_id, channel_item_id, ordering_id, current_entry_id, updated_at
(For franchise sources the cursor walks the franchise ordering; one cursor per channel item.)

**schedules**: id, channel_id, kind (`nightly`, `weekly`, `continuous`, `custom`), start_time_local, days_of_week (bitmask), block_duration_minutes, transition_seconds, paused_from, paused_until

**schedule_overrides**: id, schedule_id, date, kind (`skip_day`, `replace_item`, `pin_item`, `shift_time`), payload_json

**schedule_items** (materialized slots): id, schedule_id, channel_item_id, starts_at, ends_at_estimated, item_type (`episode`, `youtube_video`), item_id, state (`planned`, `playing`, `completed`, `skipped`, `missed`), generation (integer, bumped on regeneration)

## 6. Playback and history

**playback_sessions**: id, profile_id, device_id, schedule_item_id (nullable), item_type, item_id, plan_type (`in_app`, `deep_link`, `open_app`, `manual`), started_at, ended_at, outcome (`completed`, `partial`, `abandoned`, `unknown`)

**viewing_history**: id, profile_id, item_type, item_id, status (`started`, `in_progress`, `completed`, `skipped`), source (`player_reported`, `user_confirmed`, `inferred`), watched_at, device_id, platform, channel_id, schedule_item_id

**resume_progress**: id, profile_id, item_type, item_id, position_seconds, duration_seconds, source (`player_reported` only), updated_at, device_id
Only populated when a real player reported it. Never estimated for paid providers.

**sync_conflicts**: id, profile_id, item_type, item_id, local_json, server_json, resolution, created_at

## 7. YouTube

**youtube_channels**: id, yt_channel_id (UNIQUE), title, thumbnail_url, uploads_playlist_id, last_synced_at, etag

**youtube_subscriptions**: id, profile_id, youtube_channel_id, included (bool), priority, max_videos, exclude_shorts

**youtube_videos**: id, yt_video_id (UNIQUE), youtube_channel_id, title, published_at, duration_seconds, is_short_heuristic (bool), is_live, thumbnail_url, embeddable

**youtube_queue_items**: id, profile_id, youtube_video_id, queue_kind (`auto`, `manual`), state (`queued`, `excluded`, `watched`), added_at

**youtube_rules**: id, profile_id, newest_first, rotate_channels, exclude_shorts, exclude_watched, max_per_channel, min_duration_seconds

## 8. Key relationships

* profile 1:N library_entries, channels, viewing_history
* channel 1:N channel_items; channel_item 1:1 cursor per profile
* show 1:N episodes; episode N:M orderings (via ordering_entries)
* episode N:M crossover_events (via crossover_parts); franchise N:M shows
* schedule 1:N schedule_items (regenerable)
* provider 1:N provider_capabilities (one per platform)

## 9. Data retention

* Deleting a profile deletes its channels, cursors, history and YouTube links.
* Disconnecting YouTube revokes the Google token and deletes the stored refresh token immediately; cached public video metadata may remain.
* Account deletion removes all rows for that user.
