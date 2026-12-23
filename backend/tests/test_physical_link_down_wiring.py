"""Wiring of the PhysicalLink DOWN transition (#539, PR2c2).

Covers the polling bridge, its scheduler registration, the event-pruner
extension and the operator feed for ``physical_link_down`` Events.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import config
import polling.physical_link_bridge as bridge
import pytest
from services import event_service
from services.correlation_propagation_contract import FEATURE_FLAG_PHYSICAL_LINK_CORRELATION

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
SETTINGS = SimpleNamespace(feature_enabled=True, fresh_window_seconds=60, stale_after_seconds=1800)


@pytest.fixture
def run_bridge(monkeypatch):
    """Run one pass over a single link whose derived status is forced."""

    def _run(current: str, derived: str, won: bool = True):
        repo = MagicMock()
        repo.find_active_links.return_value = [
            {"id": "pl-1", "endpoints": ["ci-a", "ci-b"], "status": current, "capacity_gbps": 1.0}
        ]
        repo.transition_to_down.return_value = (
            {"id": "pl-1", "status": "DOWN", "event_id": "evt-1"} if won else None
        )
        repo.recover_from_polling_down.return_value = won
        repo.set_derived_status.return_value = won
        monkeypatch.setattr(bridge, "get_physical_link_repo", lambda driver=None: repo)
        monkeypatch.setattr(bridge.metric_repo, "get_metric_window", lambda *_args: [])
        monkeypatch.setattr(bridge.metric_repo, "get_latest_sample_time", lambda *_args: None)
        monkeypatch.setattr(bridge, "derive_status", lambda *_args, **_kwargs: derived)
        return repo, bridge.run_once(SETTINGS, driver=None, now=NOW)

    return _run


def test_observed_up_to_down_uses_the_atomic_transition(run_bridge):
    repo, stats = run_bridge("UP", "DOWN")

    repo.transition_to_down.assert_called_once_with("pl-1")
    repo.set_derived_status.assert_not_called()
    assert (stats["status_changes"], stats["errors"]) == (1, 0)


def test_transition_lost_to_another_run_is_not_counted_or_overwritten(run_bridge):
    repo, stats = run_bridge("UP", "DOWN", won=False)

    repo.set_derived_status.assert_not_called()
    assert (stats["status_changes"], stats["errors"]) == (0, 0)


def test_rollout_flag_off_keeps_the_plain_status_write(run_bridge, monkeypatch):
    monkeypatch.setenv(FEATURE_FLAG_PHYSICAL_LINK_CORRELATION, "false")
    monkeypatch.setattr(config, "_polling_pipeline_settings", None, raising=False)

    repo, stats = run_bridge("UP", "DOWN")

    repo.transition_to_down.assert_not_called()
    repo.set_derived_status.assert_called_once_with("pl-1", "DOWN", expected_status="UP")
    assert stats["status_changes"] == 1


@pytest.mark.parametrize(
    ("current", "derived"),
    [("UNKNOWN", "DOWN"), ("PLANNED", "DOWN"), ("UNKNOWN", "UP"), ("UP", "UNKNOWN")],
)
def test_other_changes_never_write_a_down_event(run_bridge, current, derived):
    repo, _ = run_bridge(current, derived)

    repo.transition_to_down.assert_not_called()
    repo.set_derived_status.assert_called_once_with("pl-1", derived, expected_status=current)


@pytest.mark.parametrize(
    ("age_a", "age_b", "expected"),
    [
        (1801, 1801, "DOWN"),
        (80_000, 3600, "DOWN"),
        (10, 3600, "UP"),
        (3600, None, "UNKNOWN"),
        (90_000, 3600, "UNKNOWN"),
    ],
)
def test_bridge_tells_stale_endpoints_from_silent_ones(monkeypatch, age_a, age_b, expected):
    """Before the fix a stale sample was never read, so DOWN was unreachable."""
    ages = {"ci-a": age_a, "ci-b": age_b}
    times = {ci: None if s is None else NOW - timedelta(seconds=s) for ci, s in ages.items()}

    def window(ci_id, _metric_id, start, end):
        t = times[ci_id]
        return [{"time": t, "value": 1.0}] if t is not None and start <= t <= end else []

    monkeypatch.setattr(bridge.metric_repo, "get_metric_window", window)

    def latest(ci_id, metric_id, start, end):
        rows = window(ci_id, metric_id, start, end)
        return rows[-1]["time"] if rows else None

    monkeypatch.setattr(bridge.metric_repo, "get_latest_sample_time", latest)
    link = {"id": "pl-1", "endpoints": ["ci-a", "ci-b"], "capacity_gbps": 1.0}

    samples = bridge._collect_endpoint_samples(
        link, NOW - timedelta(seconds=1800), NOW, bridge.metric_repo
    )

    assert bridge.derive_status(link, samples, now=NOW, stale_after_seconds=1800) == expected


def test_polling_down_link_recovers_to_up(run_bridge):
    repo, stats = run_bridge("DOWN", "UP")

    repo.recover_from_polling_down.assert_called_once_with("pl-1")
    repo.set_derived_status.assert_not_called()
    assert stats["status_changes"] == 1


def test_operator_down_written_meanwhile_is_not_counted_as_recovery(run_bridge):
    repo, stats = run_bridge("DOWN", "UP", won=False)

    repo.set_derived_status.assert_not_called()
    assert stats["status_changes"] == 0


@pytest.mark.parametrize("derived", ["UNKNOWN", "PLANNED"])
def test_polling_down_link_stays_down_without_fresh_samples(run_bridge, derived):
    repo, stats = run_bridge("DOWN", derived)

    repo.recover_from_polling_down.assert_not_called()
    repo.set_derived_status.assert_not_called()
    assert stats["status_changes"] == 0


def _repo_statement(driver, call) -> tuple[str, dict]:
    from repositories.physical_link_repo import PhysicalLinkRepo

    call(PhysicalLinkRepo(driver=driver))
    (captured,) = driver.mock_session.queries
    return " ".join(captured["query"].split()), captured["params"]


def test_recovery_locks_checks_ownership_and_leaves_events_alone(mock_neo4j_driver):
    query, params = _repo_statement(
        mock_neo4j_driver, lambda repo: repo.recover_from_polling_down("pl-1")
    )

    assert query == (
        "MATCH (pl:PhysicalLink {id: $link_id}) SET pl._transition_lock = true"
        " REMOVE pl._transition_lock WITH pl"
        " WHERE pl.status = 'DOWN' AND pl.down_by_polling = true"
        " SET pl.status = 'UP' REMOVE pl.down_by_polling RETURN pl.id AS id"
    )
    assert params == {"link_id": "pl-1"}


def test_operator_status_write_clears_the_polling_mark(mock_neo4j_driver):
    query, params = _repo_statement(
        mock_neo4j_driver, lambda repo: repo.update_status("pl-1", "DOWN")
    )

    assert "SET pl.status = $status, pl.down_by_polling = null RETURN" in query
    assert params == {"link_id": "pl-1", "status": "DOWN"}


def test_bridge_selects_only_down_links_it_marked_itself(mock_neo4j_driver):
    query, params = _repo_statement(mock_neo4j_driver, lambda repo: repo.find_active_links())

    assert (
        "WHERE pl.status IN $active_statuses"
        " OR (pl.status = 'DOWN' AND pl.down_by_polling = true) RETURN"
    ) in query
    assert "DOWN" not in params["active_statuses"]


def test_later_up_write_never_touches_events(mock_neo4j_driver):
    from repositories.physical_link_repo import PhysicalLinkRepo

    PhysicalLinkRepo(driver=mock_neo4j_driver).update_status("pl-1", "UP")

    queries = mock_neo4j_driver.mock_session.queries
    assert len(queries) == 1
    assert "Event" not in queries[0]["query"]


def test_registered_job_can_be_called_by_a_real_scheduler(monkeypatch):
    """A MagicMock scheduler hid that ``run_once`` was registered without its arguments."""
    import main
    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler()
    scheduler.start(paused=True)
    monkeypatch.setattr(main, "backup_scheduler", scheduler)
    monkeypatch.setattr(main, "_PHYSICAL_LINK_POLLING_ENABLED", True)
    try:
        assert main._register_physical_link_polling_bridge_job() is True
        assert scheduler.get_job("physical_link_polling_bridge") is not None
    finally:
        scheduler.shutdown(wait=False)


def test_scheduled_run_builds_settings_and_driver_at_call_time(monkeypatch):
    monkeypatch.setenv("FEATURE_CMDB_PHYSICAL_LINK_POLLING_ENABLED", "true")
    driver = object()
    calls = []
    monkeypatch.setattr(bridge, "get_db", lambda: driver)
    monkeypatch.setattr(bridge, "run_once", lambda settings, d: calls.append((settings, d)) or {})

    bridge.run_scheduled()

    assert calls[0][0].feature_enabled is True
    assert calls[0][1] is driver


def _prune_query(session) -> tuple[str, dict]:
    session.set_default_response([{"closed_count": 2}])
    assert event_service.prune_recovered_events("system-prune")["count"] == 2
    assert len(session.queries) == 1
    return " ".join(session.queries[0]["query"].split()), session.queries[0]["params"]


def test_pruner_closes_only_stale_open_unacknowledged_link_down_events(
    mock_neo4j_session, monkeypatch
):
    monkeypatch.setenv("EVENT_PRUNE_STALE_AFTER_SECONDS", "7200")

    query, params = _prune_query(mock_neo4j_session)

    assert (
        "OR (e.status = 'OPEN' AND e.event_type = $down_event_type"
        " AND (e.ack IS NULL OR e.ack = false)"
        " AND e.created_at < datetime() - duration({seconds: $stale_after_seconds}))"
    ) in query
    assert params == {
        "user": "system-prune",
        "down_event_type": "physical_link_down",
        "stale_after_seconds": 7200,
    }


def test_pruner_keeps_the_recovered_rule_and_the_audit_fields(mock_neo4j_session, monkeypatch):
    monkeypatch.delenv("EVENT_PRUNE_STALE_AFTER_SECONDS", raising=False)

    query, params = _prune_query(mock_neo4j_session)

    assert "WHERE e.status = 'RECOVERED' AND (e.ack IS NULL OR e.ack = false) OR (" in query
    assert "SET e.status = 'CLOSED', e.closed_at = datetime(), e.closed_by = $user" in query
    assert params["stale_after_seconds"] == 3600


def test_feed_shows_the_down_event_once_with_both_endpoints(mock_neo4j_session):
    from models.core import EventFeedSummary

    event = {
        "id": "evt-1",
        "ci_id": "ci-a",
        "event_type": "physical_link_down",
        "status": "OPEN",
        "severity": "CRITICAL",
        "message": "PhysicalLink pl-1 is DOWN: ci-a <-> ci-b",
        "correlation_type": "ROOT",
        "root_cause_ci_id": "pl-1",
        "affected_ci_ids": ["ci-a", "ci-b"],
        "affected_ci_count": 2,
    }
    mock_neo4j_session.set_default_response([{"e": event, "ci": {"id": "ci-a"}, "m": None}])

    rows = [EventFeedSummary(**row) for row in event_service.get_events("CONSOLE")]

    assert len(rows) == 1
    assert rows[0].ci_id == "ci-a"
    assert rows[0].metric_id is None
    assert rows[0].affected_ci_ids == ["ci-a", "ci-b"]
    assert rows[0].affected_count == 2
