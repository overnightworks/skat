"""The route that sets, changes and clears a player's private plan for the auction answers the owner's view, wakes the
table when it leaves the version alone and carries the plan to nobody else; a seated agent sets it through the
front's tool, which the table steps in the commit that would have woken the agent.
"""

import json
from contextlib import contextmanager

import pytest

from skat.engine.deal import Position
from skat.web.auction import TABLE_AUCTION_HOLD_SUFFIX, TABLE_AUCTION_PLAN_SUFFIX
from skat.web.mcp import AUCTION_PLAN_TOOL
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.web.support.agent import person_steps
from tests.web.support.playing import FOREHAND, Table
from tests.web.support.skat import FETCH, issuer_skat, unnamed_lines

pytestmark = pytest.mark.integration

skat = pytest.fixture(name="skat")(issuer_skat)

LIMIT = {"kind": "limit", "value": 30, "mode": "fixed"}
ASK_LIMIT = {"kind": "limit", "value": 18, "mode": "ask"}
JUMP = {"kind": "jump", "value": 30, "mode": None}


class Plans(Table):
    @property
    def forehand(self):
        return self.at[Position.FOREHAND]

    @property
    def middlehand(self):
        return self.at[Position.MIDDLEHAND]

    @property
    def rearhand(self):
        return self.at[Position.REARHAND]

    @property
    def onlooker(self):
        return self.watcher

    def send(self, headers, plan, command_id="plan-0001", **extra):
        return self.skat.client.post(
            f"{TABLES_PATH}/{self.table_id}{TABLE_AUCTION_PLAN_SUFFIX}",
            json={"command_id": command_id, "plan": plan, **extra},
            headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
        )

    @contextmanager
    def second_tab(self, headers):
        """The table's views to one person's other tab, read after the first it opens with."""
        self.skat.client.cookies.clear()
        with self.skat.client.stream(
            "GET", f"{TABLES_PATH}/{self.table_id}{TABLE_EVENTS_SUFFIX}", headers=headers
        ) as stream:
            messages = (
                json.loads(line.removeprefix("data: "))
                for line in unnamed_lines(stream.iter_lines())
                if line.startswith("data: ")
            )
            next(messages)
            yield messages

    def read(self, headers):
        return self.skat.client.get(f"{TABLES_PATH}/{self.table_id}", headers=headers).json()["hand"]["auction"]


@pytest.fixture
def plans(skat):
    return Plans(skat)


class TestSetting:
    def test_a_limit_set_off_turn_answers_the_owners_view_and_leaves_the_version(self, plans):
        version = plans.record.version

        answer = plans.send(plans.forehand, LIMIT)

        assert answer.status_code == 200, answer.text
        assert answer.json()["hand"]["auction"]["plan"] == LIMIT
        assert (answer.json()["version"], plans.record.version) == (version, version)

    def test_a_limit_set_off_turn_reaches_the_owners_other_tab_at_the_unchanged_version(self, plans):
        version = plans.record.version

        with plans.second_tab(plans.forehand) as messages:
            plans.send(plans.forehand, LIMIT)
            woken = next(messages)

        assert (woken["hand"]["auction"]["plan"], woken["version"]) == (LIMIT, version)

    def test_the_mode_of_a_limit_is_ask_unless_it_says_fixed(self, plans):
        answer = plans.send(plans.forehand, {"kind": "limit", "value": 30})

        assert answer.json()["hand"]["auction"]["plan"] == {"kind": "limit", "value": 30, "mode": "ask"}

    def test_a_pass_ahead_is_set_and_null_clears_it(self, plans):
        assert plans.send(plans.forehand, {"kind": "pass"}).json()["hand"]["auction"]["plan"] == {
            "kind": "pass",
            "value": None,
            "mode": None,
        }

        cleared = plans.send(plans.forehand, None, command_id="plan-0002")

        assert cleared.json()["hand"]["auction"]["plan"] is None

    def test_a_jump_set_off_turn_by_rearhand_answers_the_owners_view_and_leaves_the_version(self, plans):
        version = plans.record.version

        answer = plans.send(plans.rearhand, {"kind": "jump", "value": 30})

        assert answer.status_code == 200, answer.text
        assert answer.json()["hand"]["auction"]["plan"] == JUMP
        assert (answer.json()["version"], plans.record.version) == (version, version)

    def test_a_jump_replaces_a_limit_and_null_clears_it(self, plans):
        plans.send(plans.rearhand, ASK_LIMIT)

        replaced = plans.send(plans.rearhand, {"kind": "jump", "value": 30}, command_id="plan-0002")
        cleared = plans.send(plans.rearhand, None, command_id="plan-0003")

        assert replaced.json()["hand"]["auction"]["plan"] == JUMP
        assert cleared.json()["hand"]["auction"]["plan"] is None

    def test_the_plan_is_the_owners_alone(self, plans):
        plans.send(plans.forehand, LIMIT)

        assert plans.read(plans.forehand)["plan"] == LIMIT
        assert plans.read(plans.middlehand)["plan"] is None
        assert plans.read(plans.onlooker)["plan"] is None

    def test_a_plan_set_on_the_owners_turn_steps_and_answers_the_new_version(self, plans):
        version = plans.record.version

        answer = plans.send(plans.middlehand, {"kind": "pass"})

        assert (answer.status_code, answer.json()["version"]) == (200, version + 1)


class TestRefused:
    def test_a_value_off_the_ladder_is_refused_and_changes_nothing(self, plans):
        before = plans.record

        answer = plans.send(plans.forehand, {"kind": "limit", "value": 31})

        assert (answer.status_code, answer.json()["reason"]) == (409, "invalid-value")
        assert plans.record == before

    @pytest.mark.parametrize(
        ("sender", "value", "reason"),
        [
            pytest.param("rearhand", 31, "invalid-value", id="a-jump-off-the-ladder"),
            pytest.param("forehand", 30, "wrong-action", id="a-jump-of-forehand-who-never-bids"),
        ],
    )
    def test_a_jump_that_has_no_turn_to_say_it_or_names_no_bid_is_refused_and_changes_nothing(
        self, plans, sender, value, reason
    ):
        before = plans.record

        answer = plans.send(getattr(plans, sender), {"kind": "jump", "value": value})

        assert (answer.status_code, answer.json()["reason"], plans.record) == (409, reason, before)

    def test_a_player_without_a_chair_is_refused(self, plans):
        assert plans.send(plans.onlooker, {"kind": "pass"}).json()["reason"] == "not-seated"

    def test_signed_out_is_refused_and_changes_nothing(self, plans):
        before = plans.record

        answer = plans.send(FETCH, {"kind": "pass"})

        assert (answer.status_code, plans.record) == (401, before)

    @pytest.mark.parametrize(
        "plan",
        [
            pytest.param({"kind": "limit"}, id="a-limit-without-a-value"),
            pytest.param({"kind": "limit", "value": "30"}, id="a-value-that-is-text"),
            pytest.param({"kind": "limit", "value": 30, "mode": "maybe"}, id="a-mode-that-is-unknown"),
            pytest.param({"kind": "pass", "value": 30}, id="a-pass-with-a-value"),
            pytest.param({"kind": "jump"}, id="a-jump-without-a-value"),
            pytest.param({"kind": "jump", "value": "30"}, id="a-jump-value-that-is-text"),
            pytest.param({"kind": "jump", "value": 30, "mode": "fixed"}, id="a-jump-with-a-mode"),
            pytest.param({"kind": "stay"}, id="a-kind-that-is-unknown"),
            pytest.param({"value": 30}, id="no-kind"),
        ],
    )
    def test_a_body_that_breaks_the_contract_is_refused_and_stores_nothing(self, plans, plan):
        before = plans.record

        answer = plans.send(plans.forehand, plan)

        assert (answer.status_code, plans.record) == (422, before)

    def test_a_body_without_a_plan_is_refused(self, plans):
        answer = plans.skat.client.post(
            f"{TABLES_PATH}/{plans.table_id}{TABLE_AUCTION_PLAN_SUFFIX}",
            json={"command_id": "plan-0001"},
            headers={"origin": TEST_PUBLIC_ORIGIN, **plans.forehand},
        )

        assert answer.status_code == 422


class TestAnAgentsPlan:
    def test_a_seated_agent_is_offered_the_plan_tool(self, agent, forehand_auction):
        assert AUCTION_PLAN_TOOL in agent.listed_tools()

    def test_a_plan_set_off_turn_raises_no_version(self, agent, forehand_auction):
        version = forehand_auction.record.version

        answer = agent.set_auction_plan(forehand_auction, LIMIT)

        assert (answer.is_error, answer.json()["version"], forehand_auction.record.version) == (False, version, version)

    def test_an_ask_limit_is_in_force_in_the_ask_it_hands_back_and_null_clears_it(self, agent, middlehand_auction):
        table = middlehand_auction
        agent.set_auction_plan(table, ASK_LIMIT)
        person_steps(table, FOREHAND, TABLE_AUCTION_HOLD_SUFFIX)
        asked = agent.view(table.table_id)

        cleared = agent.set_auction_plan(table, None, command_id="agent-plan-0002")
        after = agent.view(table.table_id)

        assert (asked["awaits_you"], asked["state"]["plan"]) == (True, ASK_LIMIT)
        assert (cleared.is_error, after["state"]["version"] == asked["state"]["version"], "plan" in after["state"]) == (
            False,
            True,
            False,
        )

    @pytest.mark.parametrize(
        ("mode", "own", "waits"),
        [
            pytest.param("fixed", ["bids 18", "passes"], False, id="a-fixed-limit-passes-above-it"),
            pytest.param("ask", ["bids 18"], True, id="an-ask-limit-leaves-the-view-waiting-above-it"),
        ],
    )
    def test_a_limit_set_on_the_agents_turn_steps_at_once_and_above_it_does_as_its_mode_says(
        self, agent, middlehand_auction, mode, own, waits
    ):
        version = middlehand_auction.record.version
        table = middlehand_auction

        answer = agent.set_auction_plan(table, {"kind": "limit", "value": 18, "mode": mode})
        stepped = (answer.json()["version"], agent.own_lines(table))
        person_steps(table, FOREHAND, TABLE_AUCTION_HOLD_SUFFIX)

        assert stepped == (version + 1, ["bids 18"])
        assert (agent.own_lines(table), agent.view(table.table_id)["awaits_you"]) == (own, waits)

    def test_a_plan_is_refused_in_the_play_and_changes_nothing(self, agent, forehand_table):
        before = forehand_table.record

        answer = agent.set_auction_plan(forehand_table, LIMIT)

        assert (answer.is_error, answer.json()["reason"], forehand_table.record) == (True, "wrong-phase", before)
