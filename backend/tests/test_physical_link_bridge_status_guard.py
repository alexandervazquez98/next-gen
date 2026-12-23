"""The polling bridge must not overwrite a status it did not read (#539)."""

from __future__ import annotations

from unittest.mock import MagicMock

import config
import pytest
from polling import physical_link_bridge as bridge
from repositories.physical_link_repo import PhysicalLinkRepo
from services.correlation_propagation_contract import FEATURE_FLAG_PHYSICAL_LINK_CORRELATION


@pytest.fixture(autouse=True)
def _rollout_flag_off(monkeypatch):
    """With the flag on, UP -> DOWN goes through the atomic transition instead."""
    monkeypatch.setenv(FEATURE_FLAG_PHYSICAL_LINK_CORRELATION, "false")
    monkeypatch.setattr(config, "_polling_pipeline_settings", None, raising=False)


def _persist(read: str, derived: str, *, applied: bool = True):
    driver = MagicMock()
    session = driver.session.return_value
    session.run.return_value.single.return_value = {"id": "pl"} if applied else None
    changed = bridge._persist_status(
        PhysicalLinkRepo(driver=driver), {"id": "pl", "status": read}, derived
    )
    return changed, session.run.call_args


@pytest.mark.parametrize(
    ("read", "derived", "claimed"),
    [("UNKNOWN", "DOWN", True), ("UP", "DOWN", True), ("UP", "UNKNOWN", False)],
)
def test_bridge_write_checks_the_status_it_read_under_the_lock(read, derived, claimed):
    changed, call = _persist(read, derived)

    query = " ".join(call.args[0].split())
    lock = query.index("SET pl._transition_lock = true")
    release = query.index("REMOVE pl._transition_lock")
    check = query.index("WHERE pl.status = $expected_status")
    assert lock < release < check < query.index("SET pl.status = $status")
    assert call.kwargs == {
        "link_id": "pl",
        "expected_status": read,
        "status": derived,
        "down_by_polling": claimed,
    }
    assert changed is True


def test_a_status_changed_meanwhile_is_not_reported_as_a_bridge_change():
    changed, _ = _persist("UNKNOWN", "DOWN", applied=False)

    assert changed is False
