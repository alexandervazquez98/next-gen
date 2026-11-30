# feat-443-physical-link-polling

> **Status:** DONE — shipped in PR #543 and PR #547; released in `v1.19.9`; issue #443 closed.
> **Owner:** orchestrator → gentle-ai-worker
> **Branch base:** `main` @ `fef730e` (post v1.19.7)
> **Feature branch:** `feat/443-physical-link-polling-v2` (merged)
> **Worktree:** `.worktrees/443-physical-link-polling` (historical, merged worktree)
> **Closes:** #443
> **Delivery evidence:** PR #543 merge `564d5c6`; PR #547 merge `49d9edd`; release tag `v1.19.9`.

## Goal

Slice 4/4 of the fiber-optic / physical-link visualization chain. Wire a **scheduled bridge** between the existing interface-level polling pipeline (`snmp_worker.py` → `writer_pool.py` → `metric_values`) and the slice-3 read model. The bridge:

1. **Caches `last_polled_at` per `PhysicalLink`** (cheap traversal-free read for dashboards).
2. **Derives `status` on-read** (UP/DOWN/UNKNOWN) from the freshness and completeness of the connected CIs' `metric_values` rows.
3. **Runs as a scheduled job** (every N seconds) — does not touch `snmp_worker.py` or `writer_pool.py`.
4. **Operates behind a sub-flag** `FEATURE_CMDB_PHYSICAL_LINK_POLLING_ENABLED` (default off).

Hard rules (from issue #443 and REQ-PHYSLINK-UTIL-3):
- No changes to `snmp_worker.py`, `writer_pool.py`, or any tunnel polling path.
- No parallel state representation; `metric_values` remains the single source of truth.
- Backward-compat: tunnel `link_service` semantics unchanged.

## Design decisions (LOCKED)

| # | Decision | Value | Rationale |
|---|----------|-------|-----------|
| 1 | Polling state location | **Hybrid** — `last_polled_at` cached on node, `status` derived on-read | "single source of truth" preserved (status); `last_polled_at` is a denormalized cache, no parallel decision state |
| 2 | Status update | **Derivación completa** UP/DOWN/UNKNOWN from `metric_values` freshness + completeness | Matches decision 1; tunnel path untouched |
| 3 | Bridge trigger | **Scheduled job** every N seconds | No coupling to `writer_pool`; clean isolation; canary-friendly |
| 4 | Feature flag | **Sub-flag** `FEATURE_CMDB_PHYSICAL_LINK_POLLING_ENABLED` (default off) | Slice 4 is the most invasive slice (derives status); independent kill switch |
| 5 | Interface count per link | **2 endpoints** (model current) | Spec "3 interfaces" is illustrative; no model change in slice 4 |
| 6 | Polling source | **Reuse** `snmp_worker.py` + `writer_pool.py` | No new pollers, no new channels |
| 7 | Job interval | **60 seconds** (configurable, default 60, min 10) | Sub-minute granularity; avoid thundering herd |
| 8 | Stale threshold for UNKNOWN | **Same as slice 3** — `PHYSICAL_LINK_UTILIZATION_STALE_AFTER_SECONDS` (default 1800) | Reuse the locked config; no new env var |
| 9 | DOWN rule | **All endpoints' most-recent sample older than stale threshold** → DOWN; **any endpoint fresh** → UP; **no samples at all for either** → UNKNOWN | Maximally strict on DOWN (operator doesn't want false alarms); conservative on UNKNOWN |
| 10 | Migration | **010_physical_link_last_polled_at.cypher** | Adds `last_polled_at: datetime` nullable to `:PhysicalLink` |

## Deliverables — split into 2 PRs (chain)

### PR1 (W3-PR1) — bridge skeleton + last_polled_at cache

**LOC budget:** ≤ 400 lines
**Acceptance:** scheduled job updates `last_polled_at` for active `PhysicalLink`; integration test shows poll → bridge → node.update → read back.

**CREATE:**
- `backend/migrations/010_physical_link_last_polled_at.cypher` — `MATCH (pl:PhysicalLink) SET pl.last_polled_at = null` (idempotent default; nullable column)
- `backend/polling/physical_link_bridge.py` — `run_once(settings, driver, now)` entry point; `update_last_polled_at` calls
- `backend/tests/test_physical_link_bridge.py` — RED→GREEN for the bridge logic
- `backend/tests/test_physical_link_bridge_registration.py` — RED→GREEN for the APScheduler registration

**MODIFY:**
- `backend/models/core.py` — add `last_polled_at: datetime | None = None` to `PhysicalLink`
- `backend/repositories/physical_link_repo.py` — add `find_active_links(driver) -> list[link]` (filter by `status IN ['UP','UNKNOWN','PLANNED']` to skip explicit DOWN) and `update_last_polled_at(link_id, ts)`
- `backend/config.py` — add `FEATURE_CMDB_PHYSICAL_LINK_POLLING_ENABLED` (default false) and `PHYSICAL_LINK_POLLING_INTERVAL_SECONDS` (default 60, min 10)
- `backend/main.py` — add `_register_physical_link_polling_bridge_job()` (mirror `_register_system_status_snapshot_job` / `_register_event_prune_job` at lines 1075-1141) and call it in startup alongside the other register calls (line 608-624). The registration function must:
  - read `PHYSICAL_LINK_POLLING_ENABLED` flag and skip when off (return False)
  - call `backup_scheduler.add_job(physical_link_bridge.run_once, trigger=IntervalTrigger(seconds=PHYSICAL_LINK_POLLING_INTERVAL_SECONDS), id="physical_link_polling_bridge", name="PhysicalLink Polling Bridge", replace_existing=True, max_instances=1, coalesce=True)`
  - log registration result
  - use `from polling.physical_link_bridge import run_once` inside the function (lazy import; consistent with other registrations)
  - **must NOT** modify `snmp_worker.py`, `writer_pool.py`, `link_service.py`, or any tunnel path

### PR2 (W3-PR2) — status derivation + backward-compat

**LOC budget:** ≤ 300 lines
**Acceptance:** bridge derives UP/DOWN/UNKNOWN correctly; tunnel polling path produces byte-equivalent events; backward-compat test green.

**CREATE:**
- `backend/services/physical_link_polling_state.py` — `derive_status(link_row, endpoint_samples) -> Literal['UP','DOWN','UNKNOWN','PLANNED']`
- `backend/tests/test_physical_link_polling_state.py` — RED→GREEN for status rules
- `backend/tests/test_tunnel_polling_unchanged.py` — byte-equivalent regression (REQ-PHYSLINK-UTIL-3)

**MODIFY:**
- `backend/polling/physical_link_bridge.py` — call `derive_status(...)` per active link; write to `pl.status` only when status actually changed
- `backend/repositories/physical_link_repo.py` — add `update_status(link_id, status)` if not already present (slice 2 has it; reuse)

## TDD task breakdown

### PR1 (W3-PR1)
- [x] **T1** — RED test in `test_physical_link_bridge.py`: `find_active_links(driver)` returns `PhysicalLink` with `status IN ['UP','UNKNOWN','PLANNED']` and excludes explicit `DOWN`.
- [x] **T2** — RED test: `update_last_polled_at(link_id, ts)` sets `pl.last_polled_at` and is idempotent on repeated calls.
- [x] **T3** — RED test: `run_once(settings, driver, now=fixed)` iterates active links and updates `last_polled_at = now` when at least one endpoint has `metric_values` rows in the last 60s.
- [x] **T4** — RED test: `run_once` skips links whose endpoints have no recent `metric_values` (sets `last_polled_at = null` only if previously null; does not overwrite an old value with null).
- [x] **T5** — RED test: `run_once` is a no-op when `FEATURE_CMDB_PHYSICAL_LINK_POLLING_ENABLED=False` (returns empty stats).
- [x] **T6** — RED test in `test_physical_link_bridge_registration.py`: `_register_physical_link_polling_bridge_job()` calls `backup_scheduler.add_job(..., id="physical_link_polling_bridge", trigger=IntervalTrigger(...))` when the flag is on; returns False without registering when flag is off.
- [x] **T7** — Implement `find_active_links` + `update_last_polled_at` in `physical_link_repo.py`. T1, T2 → GREEN.
- [x] **T8** — Implement `run_once` in `physical_link_bridge.py`. T3, T4, T5 → GREEN.
- [x] **T9** — Implement scheduler registration. T6 → GREEN.
- [x] **T10** — Add `PhysicalLink.last_polled_at` field + migration 010.
- [x] **T11** — Add `FEATURE_CMDB_PHYSICAL_LINK_POLLING_ENABLED` + `PHYSICAL_LINK_POLLING_INTERVAL_SECONDS` to `config.py`.
- [x] **T12** — Verify: full backend suite green, ruff + black clean on new files.

### PR2 (W3-PR2)
- [x] **T13** — RED test in `test_physical_link_polling_state.py`: `derive_status(link, {ci_A: fresh_samples, ci_B: fresh_samples})` returns `'UP'`.
- [x] **T14** — RED test: any endpoint stale → `'UNKNOWN'`.
- [x] **T15** — RED test: all endpoints stale → `'DOWN'`.
- [x] **T16** — RED test: no samples for either endpoint → `'UNKNOWN'` (NOT DOWN — avoid false alarms).
- [x] **T17** — RED test: link with `status='PLANNED'` (capacity_gbps=null) is excluded from derivation; returned as `'PLANNED'` (no change).
- [x] **T18** — RED test in `test_tunnel_polling_unchanged.py`: snapshot of `link_service.produce_events()` output for a tunnel link is byte-equivalent before/after the bridge is enabled.
- [x] **T19** — Implement `derive_status` in `physical_link_polling_state.py`. T13-T17 → GREEN.
- [x] **T20** — Wire `derive_status` into `run_once` (call after `last_polled_at` update; only write `pl.status` when changed). Add to T3, T4 acceptance.
- [x] **T21** — Add `test_tunnel_polling_unchanged.py` regression. T18 → GREEN.
- [x] **T22** — Verify: full backend suite green, CI 11/11 expected.

## Hard constraints (do not break)

- **No changes to `backend/polling/snmp_worker.py`** (REQ-PHYSLINK-UTIL-3).
- **No changes to `backend/polling/writer_pool.py`** (REQ-PHYSLINK-UTIL-3).
- **No changes to `backend/services/link_service.py`** for tunnel paths.
- **No changes to slice 3 read model** (`physical_link_utilization.py`, `physical_link_utilization_repo`).
- **No parallel state representation** — `metric_values` remains the source of truth for actual sample data.
- **No new permission enums** — bridge writes are infrastructure-level (no user role gate).
- **No breaking changes to `PhysicalLink` wire shape** — additive field only.
- **No `freezegun`** — lambda `_now` injection (mirror slice 3 + `mqtt_runtime_status`).

## Reference evidence

- **Spec:** `openspec/changes/feat-cmdb-physical-links-runtime/specs/cmdb-physical-link-utilization/spec.md` (REQ-PHYSLINK-UTIL-1/2/3)
- **Proposal:** `openspec/changes/feat-cmdb-physical-links-runtime/proposal.md` lines 17-19, 65-104, 110-116
- **Tasks:** `openspec/changes/feat-cmdb-physical-links-runtime/tasks.md` Phase 4 (lines 86-99)
- **Slice 3 read model (frozen input):** `backend/services/physical_link_utilization.py`, `backend/repositories/physical_link_repo.py`
- **Slice 1 model:** `backend/models/core.py:98-121` (`PhysicalLink.endpoints: tuple[str, str]`)
- **Slice 1 migration:** `backend/migrations/009_physical_link_model.cypher` (`:CONNECTED_VIA` definition)
- **Polling pipeline:** `backend/polling/snmp_worker.py` (leasing), `backend/polling/writer_pool.py:317-324` (`persist_samples_and_receipts`)
- **Sample storage:** `backend/models/timescale_models.py:4-21` (`metric_values` PK)
- **Status pattern precedent:** `backend/services/mqtt_runtime_status.py`, `backend/repositories/mqtt_runtime_status_repo.py`
- **Slice 3 config precedent:** `backend/config.py:285-289` (`EventPruneSettings.stale_after_seconds`)
- **Test patterns:** `backend/tests/conftest.py:170-329` (MockNeo4jDriver), `backend/tests/test_mqtt_runtime_status.py:13-93` (`_now` lambda)
- **Existing scheduler pattern:** `backend/main.py` lines 1075-1141 (mirror `_register_system_status_snapshot_job` / `_register_event_prune_job` / `_register_metric_retention_job`)
- **AsyncIOScheduler + IntervalTrigger:** `backend/main.py:17-19, 228-262, 1075-1141, 1158-1160`

## Out of scope

- New pollers (use `snmp_worker.py`)
- Tunnel polling changes
- WebSocket / push updates for link status
- Per-interface utilization breakdown
- 5-minute or 24-hour window defaults (15 minutes locked from slice 3)
- Cross-link aggregation reasoning
- Backfill of `last_polled_at` for existing links (start at null; first job populates)

## Risk surface

1. **Status overwrite race** — operator PATCH sets `status=UP` while bridge job derives `DOWN` from stale samples. Mitigation: write only when status actually changed AND log the change.
2. **Job latency vs PATCH responsiveness** — operator PATCH sees immediate effect; bridge may overwrite it on next cycle if samples stay stale. Mitigation: documented in PR body; operator is expected to set `status=DOWN` permanently via PATCH if they want to override.
3. **Scheduler backpressure** — if job takes longer than `interval_seconds`, multiple invocations could overlap. Mitigation: idempotent updates + monotonic `last_polled_at`; if overlap occurs, last writer wins.
4. **#539 PR2 overlap** — PR2 of #539 will traverse `:CONNECTED_VIA` for correlation events. Slice 4 only READS the relationship for traversal (not the writer); no write conflict.

## Completion evidence

- PR #543 merged the bridge skeleton and `last_polled_at` cache as `564d5c6`.
- PR #547 merged status derivation and the tunnel-path regression as `49d9edd`.
- PR #545 added the migration-runner housekeeping required by `safe-rebuild.sh`.
- Both feature merge commits are contained in release tag `v1.19.9`.
- The historical `.worktrees/443-physical-link-polling` worktree is clean and its branch is merged; it may be removed by the post-release worktree cleanup.

## Log

- **L1** (issue #443, 2026-09-26): "feat(cmdb): interface-to-link polling integration" approved after slices #323, #444, and #439.
- **L2** (orchestrator, 2026-10-05): PR #543 shipped PR1 with 10 focused RED→GREEN tests; PR #545 added migration-runner housekeeping.
- **L3** (orchestrator, 2026-10-05): PR #547 shipped PR2 with 7 focused RED→GREEN tests and a byte-equivalence regression for the tunnel path.
- **L4** (orchestrator, 2026-11-02): Reconciled the stale feature document against current `main`; verified PR #543, PR #547, and `v1.19.9` ancestry. Issue #443 was closed with this delivery evidence.
