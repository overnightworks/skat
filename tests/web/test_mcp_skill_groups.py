"""The tools a table rarely needs sit in three on-request skills, and every other seated tool is the core; a fourth
on-request skill, the scoring detail, holds no tool.
"""

import itertools
import re

import pytest
from agents.skills import SkillLoad

from skat.web.mcp import LOBBY_TOOLS, SEATED_TOOLS, table_skills
from tests.web.support.member_client import MemberClient
from tests.web.support.skat import running_skat

skat = pytest.fixture(name="skat")(running_skat)

GROUPS = ["skat-endings", "skat-ramsch", "skat-series"]
ON_REQUEST = [*GROUPS, "skat-scoring"]
SENTENCE_END = re.compile(r"[.!?](?:\s|$)")


def grouped_tools():
    return {name: table_skills()[name].entry.tools for name in GROUPS}


class TestTheGroupsAreDeclaredInTheirSkillFiles:
    def test_no_tool_is_in_two_groups(self):
        every = list(itertools.chain.from_iterable(grouped_tools().values()))

        assert len(every) == len(set(every))

    def test_every_grouped_tool_is_a_seated_tool(self):
        every = set(itertools.chain.from_iterable(grouped_tools().values()))

        assert every <= SEATED_TOOLS

    def test_no_grouped_tool_is_a_lobby_tool(self):
        every = set(itertools.chain.from_iterable(grouped_tools().values()))

        assert every.isdisjoint(LOBBY_TOOLS)

    @pytest.mark.parametrize("name", ON_REQUEST)
    def test_an_on_request_skill_description_opens_at_a_skat_table_in_at_most_two_sentences(self, name):
        entry = table_skills()[name].entry

        assert entry.description.startswith("At a Skat table")
        assert len(SENTENCE_END.findall(entry.description)) <= 2

    def test_the_scoring_detail_holds_no_tool(self):
        assert table_skills()["skat-scoring"].entry.tools == ()


class TestTheFrontListsTheSkills:
    @pytest.mark.parametrize("seated", [False, True], ids=["unseated", "seated"])
    def test_skills_list_names_the_on_request_skills_with_their_tools_and_the_rules_at_join(
        self, skat, issuer, agent, seated
    ):
        if seated:
            assert not agent.open_table().is_error
        with MemberClient(skat, issuer).connected() as session:
            entries = {entry.name: entry for entry in session.listed_skills()}

        assert sorted(entries) == sorted(["skat-rules", *ON_REQUEST])
        assert {name: (entries[name].load, entries[name].tools) for name in ON_REQUEST} == {
            name: (SkillLoad.ON_REQUEST, tools) for name, tools in {**grouped_tools(), "skat-scoring": ()}.items()
        }
        assert (entries["skat-rules"].load, entries["skat-rules"].tools) == (SkillLoad.AT_JOIN, ())
