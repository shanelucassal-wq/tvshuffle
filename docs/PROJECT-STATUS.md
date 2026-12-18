# TVShuffle Project Status

**Last updated:** 2026-12-18
**Current phase:** Phase 1 (shared foundation) complete on 2026-12-18. M1 exit criterion met: both TV platforms pair against the backend on the owner's LAN, and CI runs backend tests. Waiting for owner go-ahead on Phase 2.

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
