"""MANAGES / USES / PROVIDES correlation traversal (#539, PR3).

The CI lane has no Neo4j service, so these tests pin the statements the three
traversal functions send and the in-memory same-cycle walk. The graph effects
are proven against a live Neo4j 5.15 outside the committed suite.
"""

from __future__ import annotations

import config
import pytest
from repositories import topology_repo
from services.correlation_propagation_contract import (
    FEATURE_FLAG_MANAGES_USES_PROVIDES_CORRELATION,
    FEATURE_FLAG_PHYSICAL_LINK_CORRELATION,
)
from services.relationship_types import SUPPORTED_CI_RELATIONSHIP_TYPES

BASE_WALK = "[:DEPENDS_ON|HOSTED_ON|CONNECTS_TO*1..3]"
EXTENDED_WALK = "[:DEPENDS_ON|HOSTED_ON|CONNECTS_TO|MANAGES|USES|PROVIDES*1..3]"


def _set_flags(monkeypatch, *, relationships: bool | None, links: bool = False) -> None:
    if relationships is None:
        monkeypatch.delenv(FEATURE_FLAG_MANAGES_USES_PROVIDES_CORRELATION, raising=False)
    else:
        monkeypatch.setenv(
            FEATURE_FLAG_MANAGES_USES_PROVIDES_CORRELATION, str(relationships).lower()
        )
    monkeypatch.setenv(FEATURE_FLAG_PHYSICAL_LINK_CORRELATION, str(links).lower())
    monkeypatch.setattr(config, "_polling_pipeline_settings", None, raising=False)


def _statements(session) -> dict[str, str]:
    """Run the three traversals and return the statement each one sent."""
    calls = {
        "single": lambda: topology_repo.find_open_parent_event("ci-a"),
        "index": lambda: topology_repo.build_open_parent_index(session, {("ci-a", "m-1")}),
        "adjacency": lambda: topology_repo.get_topology_relations(session, {"ci-a"}),
    }
    sent = {}
    for name, call in calls.items():
        session.queries.clear()
        call()
        (captured,) = session.queries
        sent[name] = " ".join(captured["query"].split())
    return sent


@pytest.mark.parametrize("name", ["single", "index", "adjacency"])
def test_flag_on_walks_the_three_new_types_within_depth_three(
    mock_neo4j_session, monkeypatch, name
):
    _set_flags(monkeypatch, relationships=True)

    query = _statements(mock_neo4j_session)[name]

    assert EXTENDED_WALK in query
    assert "*1..4" not in query


@pytest.mark.parametrize("flag", [None, False])
def test_flag_defaults_off_and_keeps_the_previous_statements(mock_neo4j_session, monkeypatch, flag):
    _set_flags(monkeypatch, relationships=flag)

    for query in _statements(mock_neo4j_session).values():
        assert BASE_WALK in query
        assert "MANAGES" not in query
        assert "parent <> ci" not in query


def test_new_types_also_apply_around_a_physical_link_crossing(mock_neo4j_session, monkeypatch):
    _set_flags(monkeypatch, relationships=True, links=True)

    query = _statements(mock_neo4j_session)["single"]

    hop = "-[:DEPENDS_ON|HOSTED_ON|CONNECTS_TO|MANAGES|USES|PROVIDES]->"
    assert f"(ci){hop}(h1:CI)-[:CONNECTED_VIA]->(pl:PhysicalLink)" in query
    assert "WHERE pl.status IN $propagating_link_statuses AND parent <> ci" in query


@pytest.mark.parametrize("name", ["single", "index"])
def test_a_ci_is_never_its_own_parent_when_the_graph_has_a_cycle(
    mock_neo4j_session, monkeypatch, name
):
    """A controller MANAGES an access point that DEPENDS_ON the controller."""
    _set_flags(monkeypatch, relationships=True)

    query = _statements(mock_neo4j_session)[name]

    assert f"MATCH (ci)-{EXTENDED_WALK}->(parent:CI) WHERE parent <> ci RETURN parent" in query


def test_same_cycle_walk_uses_the_new_edges_and_stops_at_depth_three(
    mock_neo4j_session, monkeypatch
):
    _set_flags(monkeypatch, relationships=True)
    chain = ["ci-a", "ci-b", "ci-c", "ci-d", "ci-e"]
    mock_neo4j_session.set_default_response(
        [
            {"source_ci_id": source, "parent_ci_id": parent}
            for source, parent in zip(chain, chain[1:], strict=False)
        ]
    )
    relations = topology_repo.get_topology_relations(mock_neo4j_session, {"ci-a"})

    def observed(*ci_ids):
        return [{"node_id": c, "metric_id": "m-1", "event_type": "AVAILABILITY"} for c in ci_ids]

    within = topology_repo.build_cycle_parent_index(observed("ci-a", "ci-d"), relations)
    beyond = topology_repo.build_cycle_parent_index(observed("ci-a", "ci-e"), relations)

    assert within[("ci-a", "m-1")] == "ci-d"
    assert ("ci-a", "m-1") not in beyond


def test_extended_walk_stays_inside_the_untouched_public_whitelist(monkeypatch):
    _set_flags(monkeypatch, relationships=True)

    assert len(SUPPORTED_CI_RELATIONSHIP_TYPES) == 6
    assert set(topology_repo.correlation_ci_relationship_types()) == set(
        SUPPORTED_CI_RELATIONSHIP_TYPES
    )
