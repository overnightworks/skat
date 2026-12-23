import pytest

from skat.web.rule_sets import RULE_SETS_PATH
from skat.web.tables import TABLES_PATH
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN

pytestmark = pytest.mark.integration

ALL_OFF = {"partner_agrees": False, "any_time": False, "refusing_costs_schneider": False}
SWITCHES = [
    pytest.param(requested, ALL_OFF | requested, id=name)
    for name, requested in {
        "all-left-out": {},
        "partner-agrees": {"partner_agrees": True},
        "any-time": {"any_time": True},
        "refusing-costs-schneider": {"refusing_costs_schneider": True},
        "all-on": {"partner_agrees": True, "any_time": True, "refusing_costs_schneider": True},
        "all-off": ALL_OFF,
    }.items()
]


class TestOpeningATable:
    @pytest.mark.parametrize(("requested", "answered"), SWITCHES)
    def test_the_opener_and_a_watcher_read_the_special_rules_of_giving_up_the_table_was_opened_with(
        self, skat, requested, answered
    ):
        headers, _ = skat.member()
        watcher, _ = skat.member()

        opened = skat.create(headers, options={"give_up": requested})
        read = skat.client.get(f"{TABLES_PATH}/{opened.json()['id']}", headers=watcher)

        assert (opened.json()["options"]["give_up"], read.json()["options"]["give_up"]) == (answered, answered)

    def test_the_receipt_names_the_switch_only_when_it_is_on(self, skat):
        headers, account = skat.member()
        skat.create(headers, command_id="switched-on", options={"give_up": {"refusing_costs_schneider": True}})
        skat.create(headers, command_id="switched-off", options={"give_up": {"refusing_costs_schneider": False}})

        payloads = {
            command: skat.store.receipts[(account.id, command)].payload for command in ("switched-on", "switched-off")
        }

        assert ("refusing_costs_schneider" in payloads["switched-on"], "give_up" in payloads["switched-off"]) == (
            True,
            False,
        )

    def test_a_table_opened_without_options_gives_up_by_the_isko(self, skat):
        headers, _ = skat.member()

        opened = skat.create(headers)

        assert opened.json()["options"]["give_up"] == ALL_OFF

    @pytest.mark.parametrize(
        "retry",
        [
            {"partner_agrees": True},
            {"partner_agrees": True, "any_time": False, "refusing_costs_schneider": False},
        ],
        ids=["same-switch-on", "switches-given-off"],
    )
    def test_a_retry_with_the_same_special_rules_is_the_same_table(self, skat, retry):
        headers, _ = skat.member()
        opened = skat.create(headers, options={"give_up": {"partner_agrees": True}}).json()

        assert skat.create(headers, options={"give_up": retry}).json() == opened
        assert len(skat.store.tables) == 1

    @pytest.mark.parametrize(
        "retry",
        [
            {},
            {"options": {"give_up": {"any_time": True}}},
            {"options": {"give_up": {"partner_agrees": True, "refusing_costs_schneider": True}}},
        ],
        ids=["without-special-rules", "other-special-rule", "added-special-rule"],
    )
    def test_other_special_rules_under_the_same_command_id_are_a_reused_id(self, skat, retry):
        headers, _ = skat.member()
        skat.create(headers, options={"give_up": {"partner_agrees": True}})

        assert skat.create(headers, **retry).status_code == 409
        assert len(skat.store.tables) == 1

    @pytest.mark.parametrize(
        "give_up",
        [
            {"partner_agrees": "yes"},
            {"any_time": 1},
            {"any_time": None},
            {"refusing_costs_schneider": 1},
            {"refusing_costs_schneider": None},
            {"other": True},
            True,
            None,
        ],
    )
    def test_refuses_special_rules_that_are_no_strict_switch_and_stores_nothing(self, skat, give_up):
        headers, _ = skat.member()

        assert skat.create(headers, options={"give_up": give_up}).status_code == 422
        assert skat.store.tables == {}


class TestARuleSet:
    @pytest.mark.parametrize(("requested", "answered"), SWITCHES)
    def test_a_saved_set_answers_and_lists_its_special_rules_of_giving_up(self, skat, requested, answered):
        headers, _ = skat.member()
        writing = {"origin": TEST_PUBLIC_ORIGIN, **headers}

        saved = skat.client.post(
            RULE_SETS_PATH, json={"name": "Abend", "options": {"give_up": requested}}, headers=writing
        )
        listed = skat.client.get(RULE_SETS_PATH, headers=headers)

        assert (saved.json()["options"]["give_up"], listed.json()["sets"][0]["options"]["give_up"]) == (
            answered,
            answered,
        )
