"""The rules of Skat are the one skill the front serves, and its text names every game and option the app plays."""

import dataclasses
import re
from typing import TYPE_CHECKING

import pytest
from agents.front_matter import parse_front_matter, split_front_matter
from agents.skills import skill_uri

from skat.engine.bock import BockOverlap, BockTrigger
from skat.engine.declaration import Announcement
from skat.engine.games import GameKind
from skat.engine.kontra import KontraDeadline, KontraReach, KontraSayer, Word
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschScoring
from skat.engine.schieberamsch import GrandHandRule, PushingRule
from skat.table.records import GiveUpOptions, RamschOccasion, TableOptions
from skat.web.mcp import RULES_SKILL_NAME, rules_skill
from tests.web.support.member_client import MemberClient
from tests.web.support.skat import running_skat

if TYPE_CHECKING:
    from enum import StrEnum

skat = pytest.fixture(name="skat")(running_skat)

# No table option answer or request carries this switch yet, so the text names it once the web can set it.
OPTIONS_NOT_YET_SET_BY_THE_WEB = frozenset({"give_up.refusing_costs_schneider"})

TOKEN_ENUMS = (
    BockOverlap,
    BockTrigger,
    DurchmarschRule,
    GrandHandRule,
    JungfrauRule,
    KontraDeadline,
    KontraReach,
    KontraSayer,
    PushingRule,
    RamschOccasion,
    RamschScoring,
)


def tokens_of(enum: type[StrEnum]) -> list[str]:
    return [f"`{member.value}`" for member in enum]


class TestTheRulesSkillOnTheFront:
    @pytest.mark.parametrize("seated", [False, True], ids=["unseated", "seated"])
    def test_an_agent_lists_the_skill_with_its_description_and_reads_the_rules(self, skat, issuer, agent, seated):
        if seated:
            assert not agent.open_table().is_error
        with MemberClient(skat, issuer).connected() as session:
            entries = session.listed_skills()
            skill = session.read_skill(skill_uri(RULES_SKILL_NAME))

        front_matter, _body = split_front_matter(rules_skill().content.decode())
        assert [entry.name for entry in entries] == [RULES_SKILL_NAME]
        assert entries[0].description == parse_front_matter(front_matter)["description"]
        assert skill.description == entries[0].description
        assert skill.body.strip() in rules_skill().content.decode()


class TestTheRulesTextNamesWhatTheAppPlays:
    @pytest.fixture(name="text")
    def text_fixture(self):
        return rules_skill().content.decode().lower()

    @pytest.fixture(name="cased_text")
    def cased_text_fixture(self):
        return rules_skill().content.decode()

    @pytest.mark.parametrize("enum", TOKEN_ENUMS, ids=lambda enum: enum.__name__)
    def test_it_names_every_token_of_a_table_option(self, text, enum):
        assert [token for token in tokens_of(enum) if token not in text] == []

    def test_it_names_every_game_type(self, text):
        assert [kind.name for kind in GameKind if kind.name.lower() not in text] == []

    def test_it_names_every_word_of_kontra_and_re(self, cased_text):
        names = [word.name.capitalize() for word in Word]

        assert [name for name in names if not re.search(rf"\b{name}\b", cased_text)] == []

    def test_it_names_every_announcement_and_the_levels_a_hand_adds(self, text):
        names = [announcement.value for announcement in Announcement if announcement is not Announcement.NONE]
        names += ["hand", "ouvert"]

        assert [name for name in names if name.lower() not in text] == []

    def test_it_names_every_option_of_a_table(self, text):
        options = [field.name for field in dataclasses.fields(TableOptions)]
        give_up = [f"give_up.{field.name}" for field in dataclasses.fields(GiveUpOptions)]

        named = [name for name in (*options, *give_up) if name not in OPTIONS_NOT_YET_SET_BY_THE_WEB]

        assert [name for name in named if name not in text] == []
