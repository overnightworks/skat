from agents.member import LEASE_SECONDS

from skat.web.end_answers import EndAnswers
from skat.web.presence import AgentLease, ChairHold, Presence
from skat.web.presence_commands import EmptyTable, NextDeal
from skat.web.wakes import Topic, WakeList
from tests.support.in_memory_leases import InMemoryLeases


class IdleScheduler:
    """A scheduler that never runs anything, for tests that do not look at the chair hold."""

    def schedule(self, delay, action):
        pass

    def cancel_all(self):
        pass


async def store_no_leave(table_id, account_id):
    pass


async def clear_no_hold(table_id, account_id):
    pass


async def nothing_due():
    return []


async def free_no_chair(table_id, account_id, absent):
    return False


async def seat_nowhere(account_id):
    return []


async def deal_no_hand(table_id, connected_accounts):
    return False


async def pause_no_table(table_id):
    pass


async def end_no_table(table_id, connected_accounts):
    return False


async def note_nothing(table_id, connected_accounts):
    return False


async def tell_no_standing(table_id, account_id):
    pass


async def lapse_no_proposal(table_id):
    return None


def idle_end_answers() -> EndAnswers:
    return EndAnswers(lapse_no_proposal)


def idle_empty_table() -> EmptyTable:
    return EmptyTable(end_no_table, note_nothing, nothing_due, nothing_due)


def idle_next_deal() -> NextDeal:
    return NextDeal(deal_no_hand, deal_no_hand, pause_no_table, pause_no_table, nothing_due)


def idle_hold(clock=lambda: 0.0, scheduler=None) -> ChairHold:
    """A chair hold whose store keeps nothing, on `clock` and `scheduler`, which by default runs nothing."""
    return ChairHold(
        clock, scheduler or IdleScheduler(), store_no_leave, store_no_leave, clear_no_hold, nothing_due, free_no_chair
    )


def idle_agent_lease() -> AgentLease:
    return AgentLease(LEASE_SECONDS, seat_nowhere)


def publish_nowhere(_topic: Topic) -> None:
    """Tells no other pod."""


def idle_wakes() -> WakeList:
    """The wakes of a deployment of one pod: nothing is told to other pods."""
    return WakeList(publish_nowhere)


def idle_presence(wakes: WakeList | None = None, leases: InMemoryLeases | None = None) -> Presence:
    return Presence(
        idle_hold(),
        idle_next_deal(),
        idle_empty_table(),
        idle_agent_lease(),
        wakes or idle_wakes(),
        leases or InMemoryLeases(),
        idle_end_answers(),
        tell_no_standing,
    )
