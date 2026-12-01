"""The member-place tests' scene: a seeded table service on a clock the test moves, and the people who sit at it."""

import itertools
import random
from dataclasses import replace
from datetime import UTC, datetime

from agents.member import PlaceRef, Standing, StandingState

from skat.table.member_place import TABLE_PLACE_KIND, Acceptance
from skat.table.records import Actor, CreateTable, OccupantKind, TableId
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.calls import call_facts
from tests.support.fake_tables import FakeTableStore, ServiceScene

OPENER = Actor(account_id="account-opener", display_name="Anna")
VISITOR = Actor(account_id="account-visitor", display_name="Ben")
CLEO = Actor(account_id="account-cleo", display_name="Cleo")
MOZART = Actor(account_id="account-mozart", display_name="Mozart", kind=OccupantKind.AGENT)
BACH = Actor(account_id="account-bach", display_name="Bach", kind=OccupantKind.AGENT)
OWNER = OPENER.account_id
START = datetime(2026, 11, 1, 12, tzinfo=UTC)
NOBODY = frozenset()
UNKNOWN_TABLE = "0" * 32


def seated_facts(account):
    return replace(call_facts(account, OWNER), agent_listens=False, owner_account=None, owner_present=False)


class Scene(ServiceScene):
    """A seeded service on a clock the test moves: Anna opened a table, and Mozart's owner is Anna."""

    def __init__(self) -> None:
        self.store = FakeTableStore(clock=lambda: self.now)
        self.now = START
        numbers = itertools.count(1)
        self.service = TableService(
            self.store,
            new_table_id=lambda: TableId(f"{next(numbers):032x}"),
            random_source=random.Random(1),  # noqa: S311 - a seeded source makes the deal reproducible
            now=lambda: self.now,
        )
        self.signals: list[tuple[frozenset[str], tuple[Standing, ...]]] = []
        self.service = self.service.with_standing_signal(self._record_signal)
        self.table_id = self.service.create(OPENER, CreateTable(command_id="command-open")).id
        self.signals.clear()

    def _record_signal(self, accounts: frozenset[str]) -> None:
        """What the store shows an agent at the moment it is told: a signal comes after its commit."""
        shown = tuple(
            standing
            for account in sorted(accounts)
            for standing in self.service.standings_of(account, serves_view=False, streaming=None)
        )
        self.signals.append((accounts, shown))

    def invite(self, agent=MOZART, *, owner=OWNER, inviter=OWNER, table_id=None, **facts):
        return self.service.invite_agent(
            TableId(table_id or self.table_id),
            call_facts(agent.account_id, owner, inviter, **facts),
        )

    def accept(self, offer, agent=MOZART, *, owner=OWNER, connected=frozenset({OWNER}), **changes):
        arguments = {"table_id": self.table_id, "invitation_id": offer.id, "epoch": offer.epoch, **changes}
        return self.service.accept_invitation(agent, owner, Acceptance(**arguments), streaming(connected))

    # reads this module's own MOZART
    def standing(self, agent=MOZART):
        return self.service.standings_of(agent.account_id, serves_view=False, streaming=None)

    def book(self, agent=MOZART):
        with self.store.begin() as transaction:
            return transaction.locked_book_entry(TableId(self.table_id), agent.account_id)

    def offers_to_the_caller(self, **facts):
        calls = [call_facts(MOZART.account_id, OWNER, **facts)]
        (offer,) = self.service.offers_at(TableId(self.table_id), calls, seated_facts).listed
        return offer

    def occupants(self):
        return [None if chair.occupant is None else chair.occupant.display_name for chair in self.table.chairs]


def active_standing(scene):
    return Standing(place=PlaceRef(kind=TABLE_PLACE_KIND, id=scene.table_id), state=StandingState.ACTIVE)


def invited_standing(scene, offer):
    return Standing(
        place=PlaceRef(kind=TABLE_PLACE_KIND, id=scene.table_id), state=StandingState.INVITED, invitation=offer
    )
