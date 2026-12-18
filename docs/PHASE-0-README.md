# TVShuffle

*Your TV. Your Shows. Your Schedule.*

TVShuffle turns your streaming subscriptions and YouTube subscriptions into your own TV network: personal channels, nightly schedules, independent episode progression, franchise chronology, and synced viewing history across Android TV, Google TV and Roku.

> **Status:** Phase 0 (research and architecture) complete. No code yet. See `docs/PROJECT-STATUS.md`.

> **Name:** "TVShuffle" is a working brand; trademark clearance has not been done. All branding is configurable.

## What TVShuffle can and cannot automate

| | Android TV / Google TV | Roku |
|---|---|---|
| Channels, schedules, episode tracking | Yes | Yes |
| YouTube playback | Inside TVShuffle | In the YouTube app, guided |
| Open Netflix, Peacock and others | Where a launch link is verified, otherwise guided | Guided only (Roku does not allow apps to launch other apps) |
| Know when a streaming episode finished | You confirm with one press | You confirm with one press |

## Repository

```
backend/      FastAPI backend and programming engine (source of truth)
android-tv/   Kotlin + Compose for TV app
roku/         SceneGraph + BrightScript app
shared/       API contracts, schemas, fixtures
docs/         Project documentation
scripts/      Dev and build helpers
```

## Documentation

* `docs/PHASE-0-REPORT.md` start here
* `docs/ARCHITECTURE.md`
* `docs/DATABASE-SCHEMA.md`
* `docs/API-CONTRACTS.md`
* `docs/PROVIDER-CAPABILITIES.md`
* `docs/KNOWN-LIMITATIONS.md`
* `docs/DEVELOPMENT-PLAN.md`
* `docs/TEST-PLAN.md`
* `docs/PROJECT-STATUS.md`
* `docs/CHANGELOG.md`

## Data attribution

This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming availability data is provided by JustWatch via TMDB. Episode data may also come from TVmaze.
