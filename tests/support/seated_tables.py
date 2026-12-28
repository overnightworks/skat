from datetime import UTC, datetime
from typing import TYPE_CHECKING

from agents.calling import callers_group

from skat.engine.bock import BockRounds
from skat.table.look_ids import DEFAULT_TABLE_STYLE, StyleId
from skat.table.records import (
    Actor,
    Chair,
    CreateTable,
    HandProgress,
    Occupant,
    OccupantKind,
    SendAway,
    Series,
    SitDown,
    TableId,
    TableOptions,
    TableRecord,
    Visibility,
)
from tests.support.attendance import streaming

if TYPE_CHECKING:
    from skat.engine.deal import Deal
    from skat.table.game_list import GameEntry, PassedInHand

NOBODY_CONNECTED = streaming()
ANNA = Actor(account_id="account-anna", display_name="Anna")
BEN = Actor(account_id="account-ben", display_name="Ben")
CLEO = Actor(account_id="account-cleo", display_name="Cleo")
OPENER = ANNA
SEATED = (ANNA, BEN, CLEO)
WAITING_SINCE = datetime(2026, 11, 1, 12, tzinfo=UTC)
MOZARTS_OWNER = "account-mozarts-owner"
MOZARTS_OWNERS_GROUPS = frozenset({callers_group(MOZARTS_OWNER)})
ANOTHER_OWNERS_GROUPS = frozenset({callers_group("account-another-owner")})
MOZART = Actor(account_id="account-mozart", display_name="Mozart", kind=OccupantKind.AGENT, owner_account=MOZARTS_OWNER)


def table_id_of(number: int) -> TableId:
    """The id a test's table of `number` has."""
    return TableId(f"{number:032x}")


def chairs_of(*seated: tuple[int, Actor], ready_seats: tuple[int, ...] = ()) -> tuple[Chair, ...]:
    """The three chairs, those of `seated` taken by their actors and the others free; `ready_seats` tapped."""
    occupants = {seat: Occupant(actor.account_id, actor.display_name, actor.kind) for seat, actor in seated}
    return tuple(Chair(seat, occupants.get(seat), ready=seat in ready_seats) for seat in (1, 2, 3))


def a_table(
    *,
    table_id: TableId | None = None,
    version: int = 1,
    chairs: tuple[Chair, ...] | None = None,
    dealer: int | None = None,
    hand: Deal | None = None,
    progress: HandProgress | None = None,
    game_list: tuple[GameEntry, ...] = (),
    passed_in_hands: tuple[PassedInHand, ...] = (),
    series: Series | None = None,
    options: TableOptions | None = None,
    bock: BockRounds | None = None,
    visibility: Visibility = Visibility.OPEN,
    style: StyleId = DEFAULT_TABLE_STYLE,
    waiting_since: datetime = WAITING_SINCE,
) -> TableRecord:
    """The record of a table with Anna, Ben and Cleo seated, no dealer, no hand, nothing played, open and Klassik;
    each keyword changes one field.
    """
    return TableRecord(
        id=table_id or TableId("0" * 32),
        version=version,
        chairs=chairs or chairs_of(*enumerate(SEATED, 1)),
        dealer=dealer,
        hand=hand,
        progress=progress or HandProgress(),
        game_list=game_list,
        passed_in_hands=passed_in_hands,
        series=series,
        options=options or TableOptions(),
        bock=bock or BockRounds.start(),
        visibility=visibility,
        style=style,
        waiting_since=waiting_since,
    )


def seated_table(
    service,
    name="",
    seats=3,
    series_length=None,
    *,
    opener=OPENER,
    people=SEATED[1:],
    options: TableOptions | None = None,
    attending=NOBODY_CONNECTED,
):
    """A table `opener` opened with the first `seats - 1` of `people` seated in seats 2 and 3; the third sitting deals
    the first hand. A `name` makes the command ids its own, so two tables of one service stay apart.
    """
    open_id = f"open-{name}" if name else "command-open"
    table_id = service.create(
        opener, CreateTable(command_id=open_id, options=options or TableOptions(), series_length=series_length)
    ).id
    for seat, person in enumerate(people[: seats - 1], start=2):
        command_id = f"sit-{name}-{seat}" if name else f"command-{person.display_name.lower()}"
        service.sit(person, SitDown(command_id, table_id, seat), attending)
    return TableId(table_id)


def table_held_by_mozart(service):
    """The id of a dealt table where Mozart, an agent, holds chair 3 beside Anna and Ben."""
    return seated_table(service, people=(SEATED[1], MOZART)).value


def send_away_by_opener(service, table_id, opener, agent):
    """`opener`, connected to the table, sends the seated `agent` away."""
    return service.send_away(
        opener,
        SendAway("command-away", table_id, agent.account_id),
        streaming(frozenset({opener.account_id})),
        sender_groups=MOZARTS_OWNERS_GROUPS,
    )


def undealt_table(service, name):
    return seated_table(service, name, seats=2)


def actor(account_id):
    return Actor(account_id=account_id, display_name="Anna")


def actor_of(position):
    return Actor(account_id=f"account-{position.name.lower()}", display_name=position.name)
