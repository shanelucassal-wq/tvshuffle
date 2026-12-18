# shared/

* `openapi.yaml` — the v1 API contract, **generated** from the backend by `scripts/export_openapi.py`. CI fails if it is stale.
  Android and Roku clients are written against this file.
* `fixtures/` — sample responses for client tests (grows from Phase 2).
* Rotation-rule and chronology semantics are documented in `docs/ARCHITECTURE.md` §4.
