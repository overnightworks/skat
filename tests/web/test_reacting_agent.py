"""A seated agent throws a reaction as a person does, through `throw_reaction`, and the table's pages read it."""

import pytest

from skat.table.reacting import REACTIONS_PER_WINDOW, Reaction
from skat.web.mcp import THROW_REACTION_TOOL
from tests.support.page_build import fixture_objects
from tests.web.support.playing import REARHAND
from tests.web.support.skat import running_skat

pytestmark = pytest.mark.integration

skat = pytest.fixture(name="skat")(running_skat)


class TestAnAgentThrowsAReaction:
    @pytest.mark.parametrize(
        "thrown",
        [
            pytest.param(Reaction.CHEERS, id="an_emote"),
            pytest.param(fixture_objects()[0], id="an_object_a_look_announces"),
        ],
    )
    def test_a_throw_by_the_agent_reaches_another_seats_table_answer_with_its_seat_and_name(
        self, agent, middlehand_auction, thrown
    ):
        table = middlehand_auction

        result = agent.call(THROW_REACTION_TOOL, table_id=table.table_id, reaction=str(thrown))
        read = table.read_as(table.at[REARHAND]).json()

        assert result.is_error is False
        assert read["reactions"] == [
            {
                "number": 1,
                "reaction": str(thrown),
                "by_seat": next(chair["seat"] for chair in read["chairs"] if chair["occupant_kind"] == "agent"),
                "by_name": next(
                    chair["occupant_name"] for chair in read["chairs"] if chair["occupant_kind"] == "agent"
                ),
            }
        ]

    def test_the_tool_lists_exactly_the_emotes_and_the_announced_objects_in_its_schema_and_names_the_objects(
        self, agent
    ):
        listed = agent.offered_every_tool().request("tools/list")
        tool = next(each for each in listed.json()["result"]["tools"] if each["name"] == THROW_REACTION_TOOL)

        assert tool["inputSchema"]["properties"]["reaction"]["enum"] == [
            *(emote.value for emote in Reaction),
            *fixture_objects(),
        ]
        assert all(announced in tool["description"] for announced in fixture_objects())

    def test_too_many_throws_in_a_row_are_refused_as_they_are_for_a_person(self, agent, middlehand_auction):
        table = middlehand_auction

        answers = [
            agent.call(THROW_REACTION_TOOL, table_id=table.table_id, reaction=str(Reaction.CLAP))
            for _ in range(REACTIONS_PER_WINDOW + 1)
        ]

        assert [answer.is_error for answer in answers] == [False] * REACTIONS_PER_WINDOW + [True]
        assert answers[-1].json() == {"reason": "too-fast"}
