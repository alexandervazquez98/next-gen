"""Wiring of the PhysicalLink DOWN transition (#539, PR2c2).

Covers the polling bridge, its scheduler registration, the event-pruner
extension and the operator feed for ``physical_link_down`` Events.
"""

from __future__ import annotations

from datetime import UTC, datetime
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
        monkeypatch.setattr(bridge, "get_physical_link_repo", lambda driver=None: repo)
        monkeypatch.setattr(bridge.metric_repo, "get_metric_window", lambda *_args: [])
        monkeypatch.setattr(bridge, "derive_status", lambda *_args, **_kwargs: derived)
        return repo, bridge.run_once(SETTINGS, driver=None, now=NOW)

    return _run


def test_observed_up_to_down_uses_the_atomic_transition(run_bridge):
    repo, stats = run_bridge("UP", "DOWN")

    repo.transition_to_down.assert_called_once_with("pl-1")
    repo.update_status.assert_not_called()
    assert (stats["status_changes"], stats["errors"]) == (1, 0)


def test_transition_lost_to_another_run_is_not_counted_or_overwritten(run_bridge):
    repo, stats = run_bridge("UP", "DOWN", won=False)

    repo.update_status.assert_not_called()
    assert (stats["status_changes"], stats["errors"]) == (0, 0)


def test_rollout_flag_off_keeps_the_plain_status_write(run_bridge, monkeypatch):
    monkeypatch.setenv(FEATURE_FLAG_PHYSICAL_LINK_CORRELATION, "false")
    monkeypatch.setattr(config, "_polling_pipeline_settings", None, raising=False)

    repo, stats = run_bridge("UP", "DOWN")

    repo.transition_to_down.assert_not_called()
    repo.update_status.assert_called_once_with("pl-1", "DOWN")
    assert stats["status_changes"] == 1


@pytest.mark.parametrize(
    ("current", "derived"),
    [("UNKNOWN", "DOWN"), ("PLANNED", "DOWN"), ("UNKNOWN", "UP"), ("UP", "UNKNOWN")],
)
def test_other_changes_never_write_a_down_event(run_bridge, current, derived):
    repo, _ = run_bridge(current, derived)

    repo.transition_to_down.assert_not_called()
    repo.update_status.assert_called_once_with("pl-1", derived)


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
