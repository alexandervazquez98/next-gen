# `/api/graph/full` caller inventory (#393)

This is the audit #393 asks for. It lists every caller of the full-topology endpoint,
`GET /api/graph/full` (`backend/routers/links.py`), and decides for each one whether
it should **migrate** to the Level-of-Detail endpoints (`/api/graph/overview`,
`/api/graph/detail/{cluster_id}`) or stay on the full graph as a documented
**exception**.

Scope rules from the #393 approval:

- `/graph/full` stays as a compatibility endpoint. This audit does not deprecate it.
- This PR changes no code. Each migration below ships as its own PR with strict TDD evidence.

Method: on `main`, search `frontend/`, `backend/`, `scripts/`, and `docs/` for
`graph/full` and for the shared fetcher `fetchGraphTopology`. Then check, from
`frontend/App.tsx`, where each caller is mounted.

## Summary

| # | Caller | Mounted? | Load pattern | Decision |
| --- | --- | --- | --- | --- |
| 1 | `LODGraphCMDB` background topology query | yes, `/cmdb` | Polled every 30 s while `/cmdb` was open | **Migrated** (fallback only) |
| 2 | `App.tsx` `exportToPythonAgent` | yes, sidebar action | One request per click | **Exception** |
| 3 | `NetworkVisualizer` | **no** (only its test imported it) | Would have polled every 5 s with raw `fetch` | **Retired** (deleted) |
| 4 | Legacy `GraphCMDB` | **no** (only its test imported it) | Two 30 s topology queries | **Retired** (deleted) |
| 5 | Cache invalidation in `App.tsx` and `VisualRelationshipEditorPage` | yes | No request of its own; refetches *active* topology queries | Follows #1 |

The only full-graph pressure in production comes from caller #1, a background query
that polls every 30 s. Caller #2 runs only when a user clicks it. The consumer that
loaded the most (`NetworkVisualizer`, polling every 5 s) is not mounted anywhere.

## Per-caller detail

### 1. `LODGraphCMDB` background topology — migrated

> **Delivered.** `useGraphTopologyQuery` now takes `{ enabled }`, and `LODGraphCMDB`
> passes `enabled: Boolean(overviewError)`. While the fallback topology loads it shows
> "Loading fallback topology…" instead of the "both failed" error. The footer locations
> catalog counts overview clusters, excluding the `location:__unassigned__` cluster.
> Tests: `components/__tests__/LODGraphCMDB.test.tsx` (`#393: …` cases) and
> `hooks/queries/resourceQueries.test.tsx` (`#393: does not fetch /graph/full topology
> when explicitly disabled`). The notes below describe the state before the migration.

- Source: `frontend/components/LODGraphCMDB.tsx:83` calls `useGraphTopologyQuery({})`.
  That calls `fetchGraphTopology` (`frontend/services/queryResources.ts:256`), and the
  query sets `refetchInterval: 30000` (`frontend/hooks/queries/useGraphTopologyQuery.ts`).
- Why it exists: the component comment says the topology is kept "for the location filter
  catalog (`allLocations`) and as the fallback path (PR6)". The overview is the
  primary render source.
- Problem: the full graph downloads and re-polls even when the overview succeeds. The
  only thing used on the happy path is the list of distinct `location_name` values.
- Migration (follow-up PR):
  1. Fetch the full graph only when the overview fails: `enabled: Boolean(overviewError)`.
     After that, the fallback is the only reason to load it.
  2. Get the location catalog from data already loaded or from a small dedicated source,
     not from the full node list. The overview clusters are keyed by location. If
     they cannot list every location, a lightweight locations list endpoint is the
     alternative; that choice belongs to the follow-up PR.
  3. RED tests: with a successful overview, no `/graph/full` request is made; with a
     failed overview, the fallback renders from `/graph/full`.

### 2. `App.tsx` `exportToPythonAgent` — exception

- Source: `frontend/App.tsx:130`. It runs `api.get("/graph/full")` once and downloads
  `cmdb_inventory.json`.
- Why it stays: an export has to be the complete inventory, and the call only happens
  on an explicit user action. It never polls.
- Documented limit: one request per click. No migration needed.

### 3. `NetworkVisualizer` — retired

> **Delivered.** The component and its test were deleted. Its only runtime dependency,
> `react-force-graph-3d`, is now unused; removing it from `package.json` is a separate
> dependency change.

- Source: `frontend/components/NetworkVisualizer.tsx:19` uses raw `fetch("/api/graph/full")`
  every 5 s through `setInterval`. It bypasses the shared `api` client (so no Bearer
  header, cookie only) and the React Query cache.
- Mount check: nothing in `frontend/App.tsx` or any other component imports it. Only
  `NetworkVisualizer.test.tsx` and doc comments in `LinkTypeLegend.tsx` and
  `PhysicalLinkPreview.tsx` mention it.
- Decision: delete the component and its test in a follow-up PR, rather than migrating
  code nobody renders. Mounting it again would need the LOD contract anyway.

### 4. Legacy `GraphCMDB` — retired

> **Delivered.** The component, its test, and the `vi.mock` stubs for it in
> `App.test.tsx` and `App.itsm-route.test.tsx` were deleted.

- Source: `frontend/components/GraphCMDB.tsx:115` and `:121` run two
  `useGraphTopologyQuery` calls (filtered and unfiltered), both polling every 30 s.
- Mount check: `/cmdb` renders `LODGraphCMDB` (`frontend/App.tsx:15`, `:262`). Only
  `components/__tests__/GraphCMDB.query.test.tsx` imports `GraphCMDB`.
- Decision: delete it in the same follow-up PR as #3, once #1 has removed the last
  runtime dependency on the shared topology query. Before deleting, check that no other
  live module imports its exported helpers.

### 5. Cache invalidation — follows #1

- `frontend/App.tsx:91` (`refreshTopologyResources`) and
  `frontend/components/VisualRelationshipEditorPage.tsx:47` invalidate
  `queryKeys.graphTopologyRoot()` after a CI or relation changes.
- Invalidation only refetches active queries. Once #1 is migrated, no topology query is
  active on the happy path, so these calls cost nothing. Keep them so the fallback and
  export stay fresh.

## Other references

- `docs/testing-environment.md` mentions `/graph/full` as a manual check. It is a document,
  not a runtime consumer.
- Nothing in `backend/` or `scripts/` calls `/graph/full`. The backend has no
  response cache for it (`link_service.get_full_graph`).

## Polling normalization

After the follow-up slices:

- No mounted view polls `/graph/full`. The overview (`useGraphOverviewQuery`) is the
  only periodic topology request on `/cmdb`.
- `/graph/full` is requested only on overview failure (fallback) or on export.
- Every remaining caller uses the shared `api` client and React Query. The raw-`fetch`
  poller goes away together with `NetworkVisualizer`.

## Follow-up slices

1. ~~**Migrate `LODGraphCMDB`** (caller #1)~~ — delivered: the fallback fetch is
   conditional and the location catalog comes from overview clusters.
2. ~~**Retire dead consumers** (callers #3 and #4)~~ — delivered: `NetworkVisualizer` and
   `GraphCMDB` were deleted with their tests, and the doc comments that named them were updated.

When both are merged, #393 can close and #214 can be re-evaluated, as its
`needs-review` comment asks.
