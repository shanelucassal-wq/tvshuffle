# TVShuffle

**Your TV. Your Shows. Your Schedule.**

TVShuffle turns your existing streaming subscriptions and YouTube subscriptions into a personal TV lineup:
your own channels, schedules and episode progression, shared across Android TV, Google TV and Roku.

> Working name. Branding is configuration: `backend/branding.json`, `android-tv/app/src/main/res/values/branding.xml`,
> `roku/components/Branding.brs` and `roku/manifest`.

## Repository

| Folder | What it is |
|---|---|
| `backend/` | FastAPI + SQLAlchemy + Alembic. The single source of truth for accounts, programming, schedules and history. |
| `android-tv/` | Native Android TV / Google TV app (Kotlin, Jetpack Compose for TV). |
| `roku/` | Native Roku channel (SceneGraph + BrightScript). |
| `shared/` | `openapi.yaml` API contract generated from the backend, plus fixtures. |
| `docs/` | Architecture, API contracts, provider capabilities, limitations, plans and status. |
| `scripts/` | Run the backend, export the API contract, package and sideload the Roku channel. |

## Status

Phase 1 (shared foundation). See [docs/PROJECT-STATUS.md](docs/PROJECT-STATUS.md).

## Quick start (Windows PC on your home network)

1. Install Python 3.12+ from python.org (tick "Add to PATH").
2. Double-click `scripts\run-backend.bat` (or run it from Command Prompt). PowerShell users can use `scripts\run-backend.ps1`.
3. Open http://localhost:8000/admin and create the owner account (a TVShuffle password only; never a streaming password).
4. Install the TV app (below), enter the address the script printed (for example `192.168.1.100:8000`), and type the code the TV shows into the admin page.

### Android TV / Google TV
Download the `tvshuffle-android-tv-debug` APK from the latest CI run (GitHub → Actions), then sideload it with
`adb connect <tv-ip>` and `adb install app-debug.apk` (enable Developer options and USB/network debugging on the TV first).
Or open `android-tv/` in Android Studio and press Run.

### Roku
Enable Developer Mode on the Roku (Home ×3, Up ×2, Right, Left, Right, Left, Right), then either upload
`roku/out/tvshuffle-roku.zip` at `http://<roku-ip>` or run
`ROKU_DEV_PASSWORD=... python scripts/roku_package.py --install <roku-ip>`.

## Development

```bash
cd backend
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest                         # backend tests
.venv/bin/python ../scripts/export_openapi.py   # regenerate shared/openapi.yaml after API changes
```

CI (GitHub Actions) runs backend tests, checks the API contract is current, builds and unit-tests the Android app,
and validates and packages the Roku channel.

## Principles

* Never store streaming-service passwords; YouTube uses official OAuth (Phase 3).
* Capabilities are data: no client hardcodes what a provider can do.
* Never claim playback, progress or a feature works unless it has been tested.
