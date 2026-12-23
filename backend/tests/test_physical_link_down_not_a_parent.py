"""A link outage Event must not absorb the failure of another CI (#539).

The ``physical_link_down`` Event is hosted by endpoint A, which may be healthy.
If it could be a correlation parent, a CI that depends on endpoint A would fail
without an Event of its own, even after the link had recovered.
"""

from __future__ import annotations

import pytest
from repositories import topology_repo
from services.correlation_propagation_contract import PHYSICAL_LINK_DOWN_EVENT_TYPE


@pytest.mark.parametrize("name", ["single", "index"])
def test_a_link_outage_event_is_never_selected_as_parent(mock_neo4j_session, name):
    if name == "single":
        topology_repo.find_open_parent_event("ci-c")
    else:
        topology_repo.build_open_parent_index(mock_neo4j_session, {("ci-c", "m-1")})

    (captured,) = mock_neo4j_session.queries
    query = " ".join(captured["query"].split())
    assert (
        "WHERE pe.status IN ['OPEN', 'ACK'] "
        "AND coalesce(pe.correlation_type, 'ROOT') = 'ROOT' "
        "AND coalesce(pe.event_type, '') <> $link_down_event_type"
    ) in query
    assert captured["params"]["link_down_event_type"] == PHYSICAL_LINK_DOWN_EVENT_TYPE
