"""The table once an account and the agents it owns have left, and which of those leavings end the running hand."""

from dataclasses import replace

import pytest

from skat.table.leaving import without_leaver
from skat.table.records import HandProgress, Occupant, OccupantKind
from skat.table.rules import hand_ended
from tests.support.played_game import table_in

HER, OTHER = "account-her", "account-other"


def person(account: str) -> Occupant:
    return Occupant(account, account, OccupantKind.PERSON)


def agent(account: str, owner: str | None) -> Occupant:
    return Occupant(account, account, OccupantKind.AGENT, owner)


HER_AGENT, HER_SECOND_AGENT = agent("account-agent", HER), agent("account-second-agent", HER)
AGENT_WITHOUT_OWNER = agent("account-unowned", None)


def a_running_hand(*occupants: Occupant, voted: tuple[int, ...] = ()):
    """A running hand with `occupants` in the first chairs, the others open, and the yes to abort of `voted`."""
    record = table_in(HandProgress(abort_yes=frozenset(voted)))
    chairs = tuple(
        replace(chair, occupant=occupants[chair.seat - 1] if chair.seat <= len(occupants) else None)
        for chair in record.chairs
    )
    return replace(record, chairs=chairs)


@pytest.mark.parametrize(
    ("occupants", "voted", "subject", "ends"),
    [
        pytest.param((person(HER), person(OTHER)), (2,), HER, True, id="she and another, the other said yes"),
        pytest.param((person(HER), person(OTHER)), (1,), HER, False, id="she and another, she said yes"),
        pytest.param((person(HER), HER_AGENT), (1,), HER, False, id="she and her agent, she said yes"),
        pytest.param((person(HER), HER_AGENT), (2,), HER, False, id="she and her agent, the agent said yes"),
        pytest.param((HER_AGENT, person(OTHER)), (2,), HER, True, id="her agent and another, the other said yes"),
        pytest.param((person(HER), person(OTHER)), (), HER, False, id="she and another, no vote"),
        pytest.param((HER_AGENT, HER_SECOND_AGENT), (1,), HER, False, id="two agents of hers, the first said yes"),
        pytest.param((HER_AGENT, HER_SECOND_AGENT), (2,), HER, False, id="two agents of hers, the second said yes"),
        pytest.param((HER_AGENT, person(OTHER)), (1,), HER, False, id="her agent and another, the agent said yes"),
        pytest.param(
            (HER_AGENT, person(OTHER)),
            (2,),
            HER_AGENT.account_id,
            True,
            id="an agent as the subject and another, the other said yes",
        ),
    ],
)
def test_a_leaving_ends_the_hand_only_when_the_yeses_that_stay_are_more_than_half(occupants, voted, subject, ends):
    before = a_running_hand(*occupants, voted=voted)

    after = without_leaver(before, subject)

    assert hand_ended(before, after) is ends


def test_her_chair_and_her_agents_are_freed_and_a_chair_that_stores_no_owner_is_left_alone():
    before = a_running_hand(person(HER), HER_AGENT, AGENT_WITHOUT_OWNER)

    after = without_leaver(before, HER)

    assert [chair.occupant for chair in after.chairs] == [None, None, AGENT_WITHOUT_OWNER]
