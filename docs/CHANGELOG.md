# Changelog

All notable changes to TVShuffle are recorded here.

## [Unreleased]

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
