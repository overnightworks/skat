"""One read of who is present: it vouches for an absence only when both the stream roster and the agent holders do."""

import pytest
from tandem import Roster

from skat.web.presence_roster import AgentHolders, Present

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("streams_settled", "agents_settled", "settled"),
    [
        pytest.param(True, True, True, id="both_settled"),
        pytest.param(True, False, False, id="unsettled_agent_holders"),
        pytest.param(False, True, False, id="unsettled_stream_roster"),
        pytest.param(False, False, False, id="both_unsettled"),
    ],
)
def test_a_read_is_settled_only_when_both_rosters_are(streams_settled, agents_settled, settled):
    streams = Roster(holders=frozenset(), settled=streams_settled)
    agents = AgentHolders(frozenset({"agent"}), settled=agents_settled)

    assert Present.of(streams, agents).settled is settled
