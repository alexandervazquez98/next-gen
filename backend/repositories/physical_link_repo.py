"""Repository for the :PhysicalLink label — feat-444-physical-link-styling (slice 2).

Slice 2/4 of the fiber-optic / physical-link visualization chain (#444). The
metadata model and migration shipped in slice 1 (#323); this module layers the
CRUD boundary on top of the same ``:PhysicalLink`` label so the legend /
preview pipeline can read and mutate physical link data end-to-end.

Mirrors the optimistic-version precedent at
``backend/repositories/cmdb_proposal_repo.py`` — every Cypher statement is
parameterized via ``$params`` so user-supplied data can never be interpolated
into the query string. Endpoints are stored as a 2-tuple on the Python side
to match the backend ``PhysicalLink`` Pydantic model and are projected back
out as a 2-list (JSON wire compatibility for the frontend DTO).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from database import get_db
from services.correlation_propagation_contract import (
    PHYSICAL_LINK_DOWN_EVENT_SEVERITY,
    PHYSICAL_LINK_DOWN_EVENT_TYPE,
)
from services.event_lock import POLL_COLLECTOR_ID

# Field set returned to callers. Keeps the projection explicit so the wire
# shape stays stable even when the underlying node gains optional fields.
_RETURN_FIELDS: tuple[str, ...] = (
    "id",
    "type",
    "endpoints",
    "status",
    "capacity_gbps",
    "install_date",
)

# Feat-443 slice 4/4: also surface the polling-bridge cache field.
_LAST_POLLED_FIELD: str = "last_polled_at"


class PhysicalLinkNotFoundError(RuntimeError):
    """Raised when a physical link id is unknown."""


class PhysicalLinkRepo:
    """Persist and query ``:PhysicalLink`` nodes."""

    def __init__(self, driver: Any | None = None):
        self._driver = driver if driver is not None else get_db()

    # ── helpers ────────────────────────────────────────────────────────────

    def _session(self):
        return self._driver.session() if hasattr(self._driver, "session") else self._driver

    def _run(self, query: str, **params: Any) -> Any:
        """Centralized runner — every query goes through here for traceability."""
        session = self._session()
        if hasattr(session, "run"):
            return session.run(query, **params)
        # Direct callable (test mock) — fall through.
        return session(query, **params) if callable(session) else session.run(query, **params)

    @staticmethod
    def _record(row: Any) -> dict[str, Any] | None:
        """Shape a Neo4j row into the wire-format dict the API expects.

        - ``endpoints`` is projected from the tuple we stored into a 2-list so
          the JSON response matches the frontend ``PhysicalLink.endpoints:
          [string, string]`` DTO byte-for-byte.
        - Only known fields are forwarded; everything else is dropped.
        """
        if row is None:
            return None

        # The dict-style access is the same on MockNeo4jRecord and on the
        # live neo4j.Record — both implement ``__getitem__`` / ``.get``.
        def _get(key: str) -> Any:
            try:
                if hasattr(row, "get"):
                    return row.get(key)
                return row[key]
            except Exception:
                return None

        out: dict[str, Any] = {}
        for field in _RETURN_FIELDS:
            out[field] = _get(field)
        # feat-443: surface the polling-bridge cache field when the
        # Cypher projection included it. Older call sites return None.
        out[_LAST_POLLED_FIELD] = _get(_LAST_POLLED_FIELD)

        # Normalise endpoints tuple -> list for the wire (JSON has no tuple).
        endpoints = out.get("endpoints")
        if endpoints is None:
            out["endpoints"] = []
        elif isinstance(endpoints, (list, tuple)):
            out["endpoints"] = list(endpoints)
        else:
            # Defensive: any other shape is coerced into a 2-list when possible.
            try:
                out["endpoints"] = list(endpoints)
            except Exception:
                out["endpoints"] = []

        return out

    # ── create ──────────────────────────────────────────────────────────────

    def create(
        self,
        *,
        link_id: str,
        link_type: str,
        endpoints: tuple[str, str],
        status: str = "UNKNOWN",
        capacity_gbps: float | None = None,
        install_date: str | None = None,
    ) -> dict[str, Any]:
        """Persist a new ``:PhysicalLink`` and return the wire-format row.

        Endpoints are stored as a 2-tuple on the node (``pl.endpoints = [a, b]``
        — Neo4j accepts a Python list and reads it back identically). The
        response projects them as a list to match the frontend DTO.

        The node and its two canonical ``CI -> PhysicalLink`` edges are written
        by one Cypher statement, so Neo4j commits them atomically. Matching the
        endpoint CIs also prevents a link from being created if an endpoint is
        removed after the service-level validation.
        """
        endpoint_a, endpoint_b = endpoints

        query = """
        MATCH (endpoint_a:CI {id: $endpoint_a})
        MATCH (endpoint_b:CI {id: $endpoint_b})
        CREATE (pl:PhysicalLink)
        SET
            pl.id = $link_id,
            pl.type = $link_type,
            pl.endpoints = [$endpoint_a, $endpoint_b],
            pl.status = $status,
            pl.capacity_gbps = $capacity_gbps,
            pl.install_date = $install_date
        CREATE (endpoint_a)-[:CONNECTED_VIA]->(pl)
        CREATE (endpoint_b)-[:CONNECTED_VIA]->(pl)
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date
        """
        params = {
            "link_id": link_id,
            "link_type": link_type,
            "endpoint_a": endpoint_a,
            "endpoint_b": endpoint_b,
            "status": status,
            "capacity_gbps": capacity_gbps,
            "install_date": install_date,
        }
        result = self._run(query, **params)
        row = result.single() if hasattr(result, "single") else result
        record = self._record(row)
        if record is None:
            raise RuntimeError("Failed to create PhysicalLink")
        return record

    # ── get_by_id ───────────────────────────────────────────────────────────

    def get_by_id(self, link_id: str) -> dict[str, Any] | None:
        query = """
        MATCH (pl:PhysicalLink)
        WHERE pl.id = $link_id
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date
        """
        result = self._run(query, link_id=link_id)
        row = result.single() if hasattr(result, "single") else result
        return self._record(row)

    # ── list ────────────────────────────────────────────────────────────────

    def list(
        self,
        *,
        ci_id: str | None = None,
        link_type: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """List PhysicalLink rows with optional ``ci_id`` / ``type`` / ``status`` filters.

        The ``ci_id`` filter is a flat match against either endpoint of the
        stored ``endpoints`` list — see feat-444 spec note. Slice 3 (#439)
        will replace this with a graph traversal via ``CONNECTED_VIA``.
        """
        params: dict[str, Any] = {
            "ci_id": ci_id,
            "link_type": link_type,
            "status": status,
            "limit": max(1, limit),
            "offset": max(0, offset),
        }
        query = """
        MATCH (pl:PhysicalLink)
        WHERE
            ($ci_id IS NULL OR $ci_id IN pl.endpoints)
            AND ($link_type IS NULL OR pl.type = $link_type)
            AND ($status IS NULL OR pl.status = $status)
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date
        ORDER BY pl.id
        SKIP $offset LIMIT $limit
        """
        result = self._run(query, **params)
        if hasattr(result, "data"):
            rows = result.data()
        elif hasattr(result, "__iter__"):
            rows = list(result)
        else:
            rows = []
        return [r for r in (self._record(row) for row in rows) if r is not None]

    # ── get_aggregate_counter_samples (slice 3/4 — feat-439) ───────────────

    # Metrics pulled per endpoint. The slice-3 spec locks these to the two
    # RFC 1213 counters used to compute utilization. Slice 4 (#443) may add
    # ifInErrors / ifOutErrors as a future extension; the slice-3 surface
    # MUST stay closed to keep the wire shape stable.
    _AGGREGATE_METRICS: tuple[str, ...] = ("ifInOctets", "ifOutOctets")

    def get_aggregate_counter_samples(
        self,
        link_id: str,
        window_seconds: int,
        now: datetime,
    ) -> dict[str, Any] | None:
        """Join ``PhysicalLink.endpoints`` with ``metric_values`` for the window.

        Returns a dict shaped like::

            {
              "physical_link": <row dict from get_by_id>,
              "endpoints": {
                "ci-A": {
                  "ifInOctets":    [{"time": dt, "value": float}, ...],
                  "ifOutOctets":   [{"time": dt, "value": float}, ...],
                  "max_sample_at": <datetime or None>,
                },
                "ci-B": { ... },
              },
            }

        Returns ``None`` when the ``PhysicalLink`` is unknown — the service
        layer maps that to HTTP 404.

        Endpoints with no samples in the window are still present in the
        output (with empty arrays + ``max_sample_at=None``) so the service
        can distinguish "endpoint exists but no data" from "endpoint
        missing entirely". The metric read is delegated to
        ``metric_repo.get_metric_window`` so it stays mockable in tests.
        """
        from repositories import metric_repo

        link = self.get_by_id(link_id)
        if link is None:
            return None

        endpoints = link.get("endpoints") or []
        if not isinstance(endpoints, (list, tuple)):
            endpoints = []
        # Endpoint list is small (max 2) — sequential fetch keeps the code
        # trivial and matches the slice-3 traffic profile. Slice 4 (#443)
        # may parallelize once polling lands.
        start = now.timestamp() - float(window_seconds)

        start_dt = datetime.fromtimestamp(start, tz=UTC)
        end_dt = now

        per_endpoint: dict[str, dict[str, Any]] = {}
        for ci_id in endpoints:
            ci_data: dict[str, Any] = {}
            max_seen: datetime | None = None
            for metric_id in self._AGGREGATE_METRICS:
                rows = metric_repo.get_metric_window(ci_id, metric_id, start_dt, end_dt)
                ci_data[metric_id] = rows
                for row in rows:
                    t = row.get("time")
                    if t is None:
                        continue
                    if max_seen is None or t > max_seen:
                        max_seen = t
            ci_data["max_sample_at"] = max_seen
            per_endpoint[ci_id] = ci_data

        return {"physical_link": link, "endpoints": per_endpoint}

    # ── update_status ───────────────────────────────────────────────────────

    def update_status(self, link_id: str, status: str) -> dict[str, Any] | None:
        """Set the ``status`` field on the matching PhysicalLink row.

        This is the operator's write. It clears ``down_by_polling``, so the
        polling bridge never recovers a ``DOWN`` the operator set.

        Returns the refreshed row, or ``None`` when the id is unknown so the
        service layer can map that to HTTP 404.
        """
        query = """
        MATCH (pl:PhysicalLink)
        WHERE pl.id = $link_id
        SET pl.status = $status,
            pl.down_by_polling = null
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date
        """
        params = {"link_id": link_id, "status": status}
        result = self._run(query, **params)
        row = result.single() if hasattr(result, "single") else result
        return self._record(row)

    # ── set_derived_status (feat-539 / T10) ─────────────────────────────────

    def set_derived_status(self, link_id: str, status: str, *, expected_status: str) -> bool:
        """Write a status the bridge derived, if the link is still as it read it.

        The bridge reads the links once and then spends time on samples, so an
        operator may change a link in between. The write lock is taken before
        the check, as in ``transition_to_down``; the operator's status wins.

        A derived ``DOWN`` is marked ``down_by_polling`` so the bridge may later
        recover it. Returns ``False`` when nothing was written.
        """
        query = """
        MATCH (pl:PhysicalLink {id: $link_id})
        SET pl._transition_lock = true
        REMOVE pl._transition_lock
        WITH pl
        WHERE pl.status = $expected_status
        SET pl.status = $status,
            pl.down_by_polling = CASE WHEN $down_by_polling THEN true ELSE null END
        RETURN pl.id AS id
        """
        result = self._run(
            query,
            link_id=link_id,
            expected_status=expected_status,
            status=status,
            down_by_polling=status == "DOWN",
        )
        return result.single() is not None

    # ── transition_to_down (feat-539 / T6) ──────────────────────────────────

    def transition_to_down(self, link_id: str) -> dict[str, Any] | None:
        """Atomically flip an ``UP`` link to ``DOWN`` and write its outage Event.

        The status change and the ``physical_link_down`` Event share one Cypher
        statement, so either both commit or neither does.

        Neo4j is read-committed, so the statement takes the link's write lock
        (the throwaway ``_transition_lock`` property) BEFORE it checks the
        status. A concurrent run waits for that lock, then reads ``DOWN`` and
        writes nothing: one transition yields at most one Event.

        The Event is hosted by endpoint A only; endpoint B is listed in
        ``affected_ci_ids``. If the endpoint A CI no longer exists the link
        still goes ``DOWN``, but no unattached Event is created.

        Returns the updated row plus ``event_id`` (``None`` without a host), or
        ``None`` when nothing changed: the id is unknown, the link was not
        ``UP``, or another run won the transition.
        """
        query = """
        MATCH (pl:PhysicalLink {id: $link_id})
        SET pl._transition_lock = true
        REMOVE pl._transition_lock
        WITH pl
        WHERE pl.status = 'UP'
        SET pl.status = 'DOWN', pl.down_by_polling = true
        WITH pl, randomUUID() AS event_id
        OPTIONAL MATCH (host:CI {id: pl.endpoints[0]})
        FOREACH (_ IN CASE WHEN host IS NULL THEN [] ELSE [1] END |
            CREATE (created:Event {
                id: event_id,
                ci_id: host.id,
                event_type: $event_type,
                status: 'OPEN',
                severity: $severity,
                message: 'PhysicalLink ' + pl.id + ' is DOWN: '
                    + pl.endpoints[0] + ' <-> ' + pl.endpoints[1],
                created_at: datetime(),
                last_seen: datetime(),
                ack: false,
                correlation_type: 'ROOT',
                root_cause_ci_id: pl.id,
                affected_ci_ids: pl.endpoints,
                affected_ci_count: size(pl.endpoints),
                poll_collector_id: $poll_collector_id
            })
            CREATE (host)-[:HAS_EVENT]->(created)
        )
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date,
            CASE WHEN host IS NULL THEN null ELSE event_id END AS event_id
        """
        result = self._run(
            query,
            link_id=link_id,
            event_type=PHYSICAL_LINK_DOWN_EVENT_TYPE,
            severity=PHYSICAL_LINK_DOWN_EVENT_SEVERITY,
            poll_collector_id=POLL_COLLECTOR_ID,
        )
        row = result.single()
        record = self._record(row)
        if record is None:
            return None
        record["event_id"] = row["event_id"]
        return record

    # ── recover_from_polling_down (feat-539 / T7) ───────────────────────────

    def recover_from_polling_down(self, link_id: str) -> bool:
        """Return a link to ``UP`` only if the bridge itself set it ``DOWN``.

        The write lock is taken before the check, as in ``transition_to_down``,
        so an operator ``DOWN`` written meanwhile is never overwritten. Events
        are left alone: a later ``UP`` does not close the outage Event.
        """
        query = """
        MATCH (pl:PhysicalLink {id: $link_id})
        SET pl._transition_lock = true
        REMOVE pl._transition_lock
        WITH pl
        WHERE pl.status = 'DOWN' AND pl.down_by_polling = true
        SET pl.status = 'UP'
        REMOVE pl.down_by_polling
        RETURN pl.id AS id
        """
        return self._run(query, link_id=link_id).single() is not None

    # ── find_active_links (feat-443 slice 4/4) ──────────────────────────────

    # Statuses the polling bridge considers "active". Excludes explicit
    # ``DOWN`` so an operator-flagged outage is not silently overwritten
    # by a derived status.
    _ACTIVE_STATUSES: tuple[str, ...] = ("UP", "UNKNOWN", "PLANNED")

    def find_active_links(self, driver: Any | None = None) -> list[dict[str, Any]]:
        """Return all ``:PhysicalLink`` rows whose status is in
        ``{UP, UNKNOWN, PLANNED}``, plus those the bridge itself set ``DOWN``.

        Used by ``polling.physical_link_bridge.run_once`` to drive
        ``last_polled_at`` cache writes. An operator ``DOWN`` is filtered at
        the Cypher level so the bridge never overwrites it.

        ``driver`` is accepted so the bridge can pass its scheduler-owned
        driver directly. The repo's stored driver is used when ``None``.
        """
        # Accept-and-ignore the driver arg — keeps the bridge call-site
        # natural without forcing a new repo per call.
        _ = driver

        active = list(self._ACTIVE_STATUSES)
        query = """
        MATCH (pl:PhysicalLink)
        WHERE pl.status IN $active_statuses
           OR (pl.status = 'DOWN' AND pl.down_by_polling = true)
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date,
            pl.last_polled_at AS last_polled_at
        ORDER BY pl.id
        """
        result = self._run(query, active_statuses=active)
        if hasattr(result, "data"):
            rows = result.data()
        elif hasattr(result, "__iter__"):
            rows = list(result)
        else:
            rows = []
        return [r for r in (self._record(row) for row in rows) if r is not None]

    # ── update_last_polled_at (feat-443 slice 4/4) ──────────────────────────

    def update_last_polled_at(self, link_id: str, ts: datetime) -> dict[str, Any] | None:
        """Stamp ``pl.last_polled_at = ts`` on the matching link.

        Idempotent. The bridge guarantees ``ts`` is never ``None`` so
        we don't model a null sentinel here — when the bridge has no
        fresh sample it does not call this method at all.

        Returns the refreshed row, or ``None`` when the id is unknown.
        """
        query = """
        MATCH (pl:PhysicalLink)
        WHERE pl.id = $link_id
        SET pl.last_polled_at = $ts
        RETURN
            pl.id AS id,
            pl.type AS type,
            pl.endpoints AS endpoints,
            pl.status AS status,
            pl.capacity_gbps AS capacity_gbps,
            pl.install_date AS install_date,
            pl.last_polled_at AS last_polled_at
        """
        params = {"link_id": link_id, "ts": ts}
        result = self._run(query, **params)
        row = result.single() if hasattr(result, "single") else result
        return self._record(row)


# Singleton helper (matches the cmdb_proposal_repo / mqtt_mapping_repo pattern).
_physical_link_repo: PhysicalLinkRepo | None = None


def get_physical_link_repo(driver: Any | None = None) -> PhysicalLinkRepo:
    global _physical_link_repo
    if _physical_link_repo is None:
        _physical_link_repo = PhysicalLinkRepo(driver=driver)
    return _physical_link_repo
