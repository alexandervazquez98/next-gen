"""CONNECTS_TO medium filter in the correlation traversal (#539, PR4).

The CI lane has no Neo4j service, so these tests pin the statements and the
parameters the traversals send. The graph effects are proven against a live
Neo4j 5.15 outside the committed suite.
"""

from __future__ import annotations

import config
import pytest
from repositories import topology_repo
from services.correlation_propagation_contract import (
    FEATURE_FLAG_CONNECTS_TO_MEDIUM_FILTER,
    FEATURE_FLAG_MANAGES_USES_PROVIDES_CORRELATION,
    FEATURE_FLAG_PHYSICAL_LINK_CORRELATION,
)

TRAVERSALS = ["single", "index", "adjacency"]


def _set_flags(monkeypatch, *, medium: bool | None, others: bool = False) -> None:
    if medium is None:
        monkeypatch.delenv(FEATURE_FLAG_CONNECTS_TO_MEDIUM_FILTER, raising=False)
    else:
        monkeypatch.setenv(FEATURE_FLAG_CONNECTS_TO_MEDIUM_FILTER, str(medium).lower())
    monkeypatch.setenv(FEATURE_FLAG_PHYSICAL_LINK_CORRELATION, str(others).lower())
    monkeypatch.setenv(FEATURE_FLAG_MANAGES_USES_PROVIDES_CORRELATION, str(others).lower())
    monkeypatch.setattr(config, "_polling_pipeline_settings", None, raising=False)


def _sent(session, name: str) -> tuple[str, dict]:
    """Run one traversal and return the statement and parameters it sent."""
    session.queries.clear()
    if name == "single":
        topology_repo.find_open_parent_event("ci-a")
    elif name == "index":
        topology_repo.build_open_parent_index(session, {("ci-a", "m-1")})
    else:
        topology_repo.get_topology_relations(session, {"ci-a"})
    (captured,) = session.queries
    return " ".join(captured["query"].split()), captured["params"]


def _excludes_tunnels(relationships: str) -> str:
    return (
        f"none(rel IN {relationships} WHERE type(rel) = 'CONNECTS_TO' "
        "AND coalesce(rel.medium, '') IN $tunnel_media)"
    )


@pytest.mark.parametrize("name", TRAVERSALS)
def test_flag_on_excludes_paths_with_a_tunnel_connects_to(mock_neo4j_session, monkeypatch, name):
    _set_flags(monkeypatch, medium=True)

    query, params = _sent(mock_neo4j_session, name)

    walk = "(ci)-[ci_rels:DEPENDS_ON|HOSTED_ON|CONNECTS_TO*1..3]->(parent:CI)"
    assert f"{walk} WHERE {_excludes_tunnels('ci_rels')}" in query
    assert params["tunnel_media"] == ["satellite", "sd_wan", "vpn"]


@pytest.mark.parametrize("name", TRAVERSALS)
@pytest.mark.parametrize("flag", [None, False])
def test_flag_defaults_off_and_keeps_the_previous_statements(
    mock_neo4j_session, monkeypatch, name, flag
):
    _set_flags(monkeypatch, medium=flag)

    query, _ = _sent(mock_neo4j_session, name)

    assert "(ci)-[:DEPENDS_ON|HOSTED_ON|CONNECTS_TO*1..3]->(parent:CI)" in query
    assert "medium" not in query


@pytest.mark.parametrize("name", TRAVERSALS)
def test_hops_around_a_physical_link_are_filtered_too(mock_neo4j_session, monkeypatch, name):
    _set_flags(monkeypatch, medium=True, others=True)

    query, _ = _sent(mock_neo4j_session, name)

    gate = "pl.status IN $propagating_link_statuses"
    branches = [part for part in query.split("UNION") if ":PhysicalLink" in part]
    assert len(branches) == 6
    for branch in branches:
        assert gate in branch
        hops = branch.count("PROVIDES]->")
        if hops:
            names = ", ".join(f"r{i}" for i in range(1, 4) if f"[r{i}:" in branch)
            assert names.count("r") == hops
            assert _excludes_tunnels(f"[{names}]") in branch
        else:
            assert "medium" not in branch


@pytest.mark.parametrize("name", ["single", "index"])
def test_the_filter_combines_with_the_self_parent_exclusion(mock_neo4j_session, monkeypatch, name):
    _set_flags(monkeypatch, medium=True, others=True)

    query, _ = _sent(mock_neo4j_session, name)

    assert f"WHERE {_excludes_tunnels('ci_rels')} AND parent <> ci RETURN parent" in query
