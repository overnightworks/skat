from agents.mcp_server import ResourceChanges
from webauth.ports import AgentFacts

from skat.web.end_answers import EndAnswers
from skat.web.presence import Presence
from skat.web.presence_commands import AgentLeases, AskPulse, ChairHold, EmptyTable, NextDeal
from skat.web.wakes import Topic, WakeList
from tests.support.in_memory_lease_record import InMemoryAgentPlace, InMemoryLeaseRecord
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


async def pulse_no_ask(table_id):
    return False


async def lapse_no_proposal(table_id):
    return None


def idle_end_answers() -> EndAnswers:
    return EndAnswers(lapse_no_proposal)


def idle_empty_table() -> EmptyTable:
    return EmptyTable(end_no_table, note_nothing, nothing_due, nothing_due)


def idle_ask_pulse() -> AskPulse:
    return AskPulse(nothing_due, pulse_no_ask)


def idle_next_deal() -> NextDeal:
    return NextDeal(deal_no_hand, deal_no_hand, pause_no_table, pause_no_table, nothing_due)


def idle_hold(clock=lambda: 0.0, scheduler=None) -> ChairHold:
    """A chair hold whose store keeps nothing, on `clock` and `scheduler`, which by default runs nothing."""
    return ChairHold(
        clock, scheduler or IdleScheduler(), store_no_leave, store_no_leave, clear_no_hold, nothing_due, free_no_chair
    )


AGENT_ISSUER = "https://issuer.test.invalid/realms/skat"
AGENT_FACTS = AgentFacts(owner="owner-subject", name="Nova")


def idle_agent_leases(record: InMemoryLeaseRecord | None = None, seated_tables=seat_nowhere) -> AgentLeases:
    """The agents' leases over `record`, which keeps none by default, of agents who sit at the tables `seated_tables`
    answers.
    """
    return AgentLeases(record or InMemoryLeaseRecord(), AGENT_ISSUER, seated_tables)


def idle_changes() -> ResourceChanges:
    """The resource changes over a place that records nothing."""
    return ResourceChanges(InMemoryAgentPlace())


class DeadChanges(ResourceChanges):
    """Resource changes whose subscription has failed for good."""

    @property
    def dead(self) -> bool:
        return True


def publish_nowhere(_topic: Topic) -> None:
    """Tells no other pod."""


def idle_wakes() -> WakeList:
    """The wakes of a deployment of one pod: nothing is told to other pods."""
    return WakeList(publish_nowhere)


def idle_presence(
    wakes: WakeList | None = None,
    leases: InMemoryLeases | None = None,
    agents: AgentLeases | None = None,
    changes: ResourceChanges | None = None,
) -> Presence:
    return Presence(
        idle_hold(),
        idle_next_deal(),
        idle_empty_table(),
        idle_ask_pulse(),
        agents or idle_agent_leases(),
        wakes or idle_wakes(),
        leases or InMemoryLeases(),
        idle_end_answers(),
        tell_no_standing,
        changes or idle_changes(),
    )
