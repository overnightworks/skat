import json

import pytest

from skat.web.mcp import AUCTION_PASS_TOOL, CONTINUE_AFTER_RESULT_TOOL, OPEN_TABLE_TOOL
from tests.web.support.playing import FOREHAND, MIDDLEHAND, PLAIN_HAND, REARHAND
from tests.web.support.ramsch_stage import AgentRamschTable
from tests.web.support.skat import issuer_skat
from tests.web.support.table_read import equals_the_page_where_it_holds_a_value

pytestmark = pytest.mark.integration

RAMSCH = {
    "ramsch": {"occasion": "passed-in", "scoring": "points", "jungfrau": "doubles-loser", "durchmarsch": "wins-120"}
}


skat = pytest.fixture(name="skat")(issuer_skat)


class TestAnAgentAtARamschTable:
    def test_the_tool_that_opens_a_table_takes_the_ramsch_options_and_answers_them(self, skat, agent):
        agent.admitted()
        tools = {tool["name"]: tool for tool in agent.request("tools/list").json()["result"]["tools"]}

        opened = agent.open_table(options=RAMSCH)

        assert "ramsch" in json.dumps(tools[OPEN_TABLE_TOOL]["inputSchema"])
        assert opened.json()["options"]["ramsch"] == {**RAMSCH["ramsch"], "pushing": None}

    def test_plays_a_whole_ramsch_with_play_card_and_continues_after_its_result(self, skat, agent):
        table = AgentRamschTable(skat, agent, RAMSCH)
        assert not agent.take_step(AUCTION_PASS_TOOL, table, command_id="agent-pass").is_error
        table.passes(REARHAND)
        table.passes(FOREHAND)

        for number, played in enumerate(PLAIN_HAND, 1):
            if table.holder_of(played) is MIDDLEHAND:
                assert not agent.play(table, played, command_id=f"agent-card-{number:02d}").is_error
            else:
                table.accepted(played)

        result = agent.read(table.table_id).json()["result"]
        assert equals_the_page_where_it_holds_a_value(result, table.result())
        assert (result["kind"], result["ordinal"]) == ("ramsch", 1)
        tapped = agent.call(
            CONTINUE_AFTER_RESULT_TOOL,
            table_id=table.table_id,
            command_id="agent-tap",
            ordinal=result["ordinal"],
            series=1,
        )
        assert not tapped.is_error
        assert [chair.get("ready", False) for chair in agent.read(table.table_id).json()["chairs"]] == [
            True,
            False,
            False,
        ]
