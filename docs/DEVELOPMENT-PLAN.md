# TVShuffle Development Plan

**Status:** Proposed (Phase 0). Phase 1 begins only after owner approval.

## 1. Development environment (owner's Windows PC, all free)

| Tool | Purpose |
|---|---|
| Git and a private repository (local, or a free private GitHub repo if approved) | Source control |
| Python 3.12+, `uv` or `pip`, virtualenv | Backend |
| FastAPI, Uvicorn, SQLAlchemy 2, Alembic, Pydantic, httpx, pytest | Backend libraries |
| Android Studio (bundled JDK) | Android TV app, emulator for Android TV and Google TV images |
| ADB over network | Sideloading to the owner's Google TV or Android TV |
| VS Code with the BrightScript Language extension | Roku development |
| Roku device in Developer Mode | Sideloading via the Roku's web installer; required (no emulator) |
| Google Cloud project (free) | YouTube Data API key and OAuth client of type "TVs and Limited Input devices" |
| TMDB account and API key (free, non commercial) | Show metadata |

Secrets (API keys, OAuth client secret, encryption key) live in a `.env` file that is git ignored; a `.env.example` documents the names.

## 2. Repository layout

```
TVShuffle/
  backend/        FastAPI app, engine, adapters, Alembic migrations, tests
  android-tv/     Gradle project, Compose for TV
  roku/           manifest, components/, source/, images/
  shared/         openapi.yaml, JSON schemas, fixtures, rules docs
  docs/           all project documentation
  scripts/        dev setup, branding generator, Roku package and sideload, seed data
  README.md
```

## 3. Milestones

| Milestone | Contents | Exit criteria |
|---|---|---|
| **M0** Phase 0 | This documentation | Owner approval |
| **M1** Foundation | Repo, backend skeleton, migrations, pairing, profiles, branding endpoint, OpenAPI frozen v1 draft; Android and Roku shells that pair and list profiles | Both TVs pair against the backend on the owner's LAN; CI runs backend tests |
| **M2** Library | TMDB/TVmaze import, My Shows, episode lists, watched marking | Add Survivor, The Waltons, The Blacklist on both apps; mark episodes watched on one, see it on the other |
| **M3** Engine | Channels, rotation rules, cursors, schedules, guide, skip and recalc, playback plans with manual fallback, completion prompt | The spec's three night example reproduces exactly; skip recalculates future nights on both apps |
| **M4** YouTube | Device flow OAuth, subscriptions, uploads, rules, queues, in app playback on Android, manual on Roku | New uploads from 5 chosen channels appear in a mixed channel; watched videos don't repeat |
| **M5** Chronology | Franchise model, broadcast/story/franchise modes, crossover expansion, admin correction page, Chicago dataset | Chicago franchise plays crossovers in order without skipping parts |
| **M6** Providers | Android deep link verification for owner's services, link templates, fallback chain | Each owned service recorded as verified, open app only, or manual, on each owned device |
| **M7** Personal testing | Daily use on the owner's TVs, fix list | Owner sign off |
| **M8** Commercial assessment | Per spec Phase 8 | Report to owner |

## 4. Workstream coordination

* Contracts first: each milestone starts by updating `shared/openapi.yaml` and fixtures. Client work begins only once the contract for that milestone is merged.
* Android leads on each new screen; Roku implements the same screen against the same fixtures in the same milestone, so platforms never drift by more than one milestone.
* Backend features ship with contract tests that both clients' fixtures are generated from.

## 5. Recommended sequence summary

Backend and contracts → Android shell → Roku shell → engine → Android screens → Roku screens → YouTube → chronology → provider verification → whole household testing.

## 6. Definition of done (any feature)

* Contract documented, backend tests passing.
* Works on Android TV and Roku (or the limitation is documented in KNOWN-LIMITATIONS.md).
* Tested on a real device, not only an emulator, when it involves playback or handoff.
* PROJECT-STATUS.md and CHANGELOG.md updated.
