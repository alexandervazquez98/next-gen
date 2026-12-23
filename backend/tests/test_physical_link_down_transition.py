"""Contract of the atomic PhysicalLink UP -> DOWN transition (#539, PR2c1).

``PhysicalLinkRepo.transition_to_down`` flips the link status and writes the
descendant ``physical_link_down`` Event in ONE Cypher statement. The CI lane has
no Neo4j service container, so these tests pin the statement and its parameters
through the public repository method; the graph effects and the concurrency
guarantee are proven against a live Neo4j 5.15 outside the committed suite.
"""

from __future__ import annotations

import re

import pytest
from services import correlation_propagation_contract as contract
from services.event_lock import POLL_COLLECTOR_ID

LINK_ID = "pl-fiber-001"


def _row(event_id: str | None = "evt-1") -> dict:
    return {
        "id": LINK_ID,
        "type": "fiber",
        "endpoints": ["ci-a", "ci-b"],
        "status": "DOWN",
        "capacity_gbps": 10.0,
        "install_date": None,
        "event_id": event_id,
    }


@pytest.fixture
def repo(mock_neo4j_driver):
    from repositories.physical_link_repo import PhysicalLinkRepo

    return PhysicalLinkRepo(driver=mock_neo4j_driver)


@pytest.fixture
def captured(mock_neo4j_driver, repo):
    """Run one winning transition and return its single captured statement."""
    mock_neo4j_driver.mock_session.set_default_response([_row()])
    repo.transition_to_down(LINK_ID)
    queries = mock_neo4j_driver.mock_session.queries
    assert len(queries) == 1, "status flip and Event write must share one statement"
    return " ".join(queries[0]["query"].split()), queries[0]["params"]


def _created_event_body(query: str) -> str:
    bodies = re.findall(r"CREATE \(created:Event \{(.*?)\}\)", query)
    assert len(bodies) == 1
    return bodies[0]


def test_contract_owns_the_down_event_vocabulary():
    assert contract.PHYSICAL_LINK_DOWN_EVENT_TYPE == "physical_link_down"
    assert contract.PHYSICAL_LINK_DOWN_EVENT_SEVERITY == "CRITICAL"


def test_transition_creates_a_critical_open_event(captured):
    query, params = captured
    body = _created_event_body(query)

    assert "SET pl.status = 'DOWN'" in query
    assert "event_type: $event_type" in body
    assert "severity: $severity" in body
    assert "status: 'OPEN'" in body
    assert "ack: false" in body
    assert "created_at: datetime()" in body
    assert params["event_type"] == "physical_link_down"
    assert params["severity"] == "CRITICAL"
    assert params["poll_collector_id"] == POLL_COLLECTOR_ID


def test_event_root_cause_is_the_physical_link(captured):
    query, params = captured

    assert "root_cause_ci_id: pl.id" in _created_event_body(query)
    assert params["link_id"] == LINK_ID


def test_event_affects_both_endpoints(captured):
    body = _created_event_body(captured[0])

    assert "affected_ci_ids: pl.endpoints" in body
    assert "affected_ci_count: size(pl.endpoints)" in body


def test_event_is_hosted_by_endpoint_a_only(captured):
    query, _ = captured

    assert "OPTIONAL MATCH (host:CI {id: pl.endpoints[0]})" in query
    assert "ci_id: host.id" in _created_event_body(query)
    assert re.findall(r"\([^()]*\)-\[:HAS_EVENT\]->\([^()]*\)", query) == [
        "(host)-[:HAS_EVENT]->(created)"
    ]


def test_status_is_checked_only_after_the_link_write_lock_is_held(captured):
    """Neo4j is read-committed: checking before locking lets two runs both win."""
    query, _ = captured
    lock = query.index("SET pl._transition_lock = true")
    release = query.index("REMOVE pl._transition_lock")
    guard = query.index("WHERE pl.status = 'UP'")
    flip = query.index("SET pl.status = 'DOWN'")

    assert lock < release < guard < flip < query.index("CREATE (created:Event")


def test_statement_targets_only_the_requested_link_and_writes_the_full_event(captured):
    query, _ = captured
    body = _created_event_body(query)
    message = (
        "message: 'PhysicalLink ' + pl.id + ' is DOWN: ' "
        "+ pl.endpoints[0] + ' <-> ' + pl.endpoints[1]"
    )

    assert query.startswith("MATCH (pl:PhysicalLink {id: $link_id}) SET")
    assert "WITH pl, randomUUID() AS event_id" in query
    assert re.search(r"\bid: event_id,", body)
    assert "CASE WHEN host IS NULL THEN null ELSE event_id END AS event_id" in query
    assert message in body
    assert "last_seen: datetime()" in body
    assert "correlation_type: 'ROOT'" in body
    assert "poll_collector_id: $poll_collector_id" in body
    assert re.findall(r"SET (pl\..+?) (?:REMOVE|WITH)", query) == [
        "pl._transition_lock = true",
        "pl.status = 'DOWN', pl.down_by_polling = true",
    ]


def test_winning_transition_returns_the_link_and_event_id(mock_neo4j_driver, repo):
    mock_neo4j_driver.mock_session.set_default_response([_row()])

    row = repo.transition_to_down(LINK_ID)

    assert row["status"] == "DOWN"
    assert row["endpoints"] == ["ci-a", "ci-b"]
    assert row["event_id"] == "evt-1"


def test_lost_or_inapplicable_transition_returns_none(mock_neo4j_driver, repo):
    mock_neo4j_driver.mock_session.set_default_response([])

    assert repo.transition_to_down(LINK_ID) is None


def test_missing_host_still_transitions_without_an_orphan_event(mock_neo4j_driver, repo, captured):
    query, _ = captured
    assert "FOREACH (_ IN CASE WHEN host IS NULL THEN [] ELSE [1] END |" in query

    mock_neo4j_driver.mock_session.set_default_response([_row(event_id=None)])
    row = repo.transition_to_down(LINK_ID)

    assert row["status"] == "DOWN"
    assert row["event_id"] is None


def test_update_status_stays_a_plain_status_write(mock_neo4j_driver, repo):
    """Regression: the existing writer neither gains an Event nor an extra key."""
    mock_neo4j_driver.mock_session.set_default_response([_row()])

    row = repo.update_status(LINK_ID, "DOWN")

    assert "Event" not in mock_neo4j_driver.mock_session.queries[0]["query"]
    assert "event_id" not in row
