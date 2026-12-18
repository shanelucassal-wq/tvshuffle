# TVShuffle Test Plan

**Status:** Draft (Phase 0).

## 1. Test levels

| Level | Tooling | Scope |
|---|---|---|
| Backend unit | pytest | Rotation rules, cursor advance, chronology resolver, crossover expansion, capability resolution |
| Backend integration | pytest + httpx against a temp SQLite DB | Every endpoint in API-CONTRACTS.md |
| Contract | OpenAPI diff in CI; fixtures validated against schemas | Prevents client drift |
| Android | JUnit, Compose UI tests, emulator (Android TV and Google TV images) | Screens, D pad focus, offline queue |
| Roku | Manual scripted tests on device; optional unit tests with the Roku "rooibos" framework | Screens, focus, network errors |
| Device | Owner's real TVs | Handoffs, YouTube playback, cross device sync |

## 2. Scenarios (from specification section 11)

| # | Scenario | Expected result |
|---|---|---|
| T1 | Add and remove shows | Show appears in My Shows on both platforms; removing keeps history |
| T2 | Create channel with Survivor, Waltons, Blacklist, round robin | Guide shows S1E1 of each on night 1, S1E2 on night 2, S1E3 on night 3 |
| T3 | Schedule multiple channels with different start times and days | Guide grid matches schedule rules; DST change handled |
| T4 | Advance independently | Completing Waltons S1E1 twice in a row (manual extra) doesn't move Survivor |
| T5 | Skip episode | Cursor moves, future slots regenerate with new generation number on both clients |
| T6 | Resume programming after pause | Paused schedule produces no slots; resume continues from cursor |
| T7 | Sync history | Mark watched on Roku; Android shows it within one refresh |
| T8 | Switch devices mid evening | Start YouTube video on Android, stop at 5:00; Home on Android shows resume at 5:00; Roku shows "partially watched" (no resume claim on Roku) |
| T9 | YouTube subscriptions | Device flow connects; subscribed channels list matches the account |
| T10 | New upload discovery | Uploading test channel's new video appears after next sync within configured rules |
| T11 | YouTube queue rules | Shorts excluded when set; watched videos not re queued; max per channel enforced |
| T12 | Franchise chronology | Chicago story mode returns a different order from broadcast where curated data says so |
| T13 | Crossover ordering | Starting part 2 of a crossover first is blocked or warned; part 1 is scheduled before it |
| T14 | Provider handoff (Android) | Verified link opens provider at the expected level; completion prompt appears on return |
| T15 | Unsupported provider fallback | Missing app → `ActivityNotFoundException` → next plan; Roku always shows manual card |
| T16 | Remote navigation | Every screen fully operable with D pad, Back, Select; focus never lost |
| T17 | Network interruption | Events queued offline are delivered once on reconnect; no duplicate history |
| T18 | Multiple profiles | Channels, history and YouTube connections isolated per profile; PIN enforced |
| T19 | Security | Requests with another account's profile ID rejected; revoked device token rejected |
| T20 | Capability honesty | No UI string claims automation the matrix doesn't support (reviewed per release) |

## 3. Device matrix

To be filled once the owner lists devices: model, OS version, platform, which providers installed.

## 4. Completion rule

A feature is complete only when its scenarios pass on real hardware for each platform it claims to support.
