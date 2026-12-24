"""A table that plays „Brötchen und Baguette“ keeps who sat in every hand all three passed in, per series, on real
Postgres. The options go to the create command itself, so the store is proven without a route.
"""

from contextlib import nullcontext
from dataclasses import replace
from operator import attrgetter

import pytest
from sqlalchemy import select

from skat.engine.bock import BockOptions, BockOverlap, BockTrigger
from skat.engine.deal import Position, positions_from
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschOptions, RamschScoring
from skat.store.passed_in_hands import passed_in_hands
from skat.store.tables import PostgresTableTransactions
from skat.table.auction_plans import AUCTION_PLAN, AUCTION_STEP, AuctionPlanCommand
from skat.table.game_list import PassedInHand, RamschEntry
from skat.table.hand_abort import AGREE_TO_ABORT, AbortVoteCommand
from skat.table.ready import MARK_READY, ReadyCommand
from skat.table.records import (
    Actor,
    BaguetteOptions,
    Ending,
    OccupantKind,
    PassAhead,
    RamschOccasion,
    RamschSetting,
    SitDown,
    StandUp,
    TableId,
    TableOptions,
)
from skat.table.rules import STAND_UP
from skat.table.series_end import AGREE_TO_END_SERIES, SeriesEndCommand
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.faulty_tables import BothReadBeforeEitherWrites
from tests.support.open_chairs import actor_at
from tests.support.seated_tables import MOZART, OPENER, SEATED, seated_table
from tests.support.series_store import (
    ALL_THREE,
    PEOPLE,
    pass_command,
    pass_on,
    pass_the_hand_in,
    race,
    read,
    seat_on,
    tap_all,
)
from tests.support.stored_game import Game, StoredHand, ended_at, restarted, seated_table_id

pytestmark = pytest.mark.integration

BAGUETTE = TableOptions(baguette=BaguetteOptions())
RAMSCH = RamschSetting(
    RamschOccasion.PASSED_IN,
    RamschOptions(RamschScoring.SKAT_TO_LOSER, JungfrauRule.OFF, DurchmarschRule.WINS_120_FLAT),
)
DORA = Actor("account-dora", "Dora")
PERSONS = (OccupantKind.PERSON,) * 3


def the_first_three(after_game):
    return PassedInHand(
        seat_accounts=("account-anna", "account-ben", "account-cleo"),
        seat_names=("Anna", "Ben", "Cleo"),
        seat_kinds=PERSONS,
        after_game=after_game,
    )


def with_dora_at(seat, after_game):
    accounts = ["account-anna", "account-ben", "account-cleo"]
    names = ["Anna", "Ben", "Cleo"]
    accounts[seat - 1], names[seat - 1] = DORA.account_id, DORA.display_name
    return PassedInHand(tuple(accounts), tuple(names), PERSONS, after_game)


def recorded(transactions, table_id):
    return read(transactions, table_id).passed_in_hands


def deal_next(service, table_id):
    assert service.server_steps().deal_next(TableId(table_id), nullcontext(streaming(ALL_THREE))) is True


def play_a_game(service, transactions, stored, table_id):
    """The hand dealt last is played to its thirtieth card, which adds it to the game list."""
    Game(service, transactions, stored, table_id).play_legally(30)


def weiter(service, table_id, ordinal=1):
    for seat, person in PEOPLE.items():
        command = ReadyCommand(f"weiter-{ordinal}-{seat}", table_id, ordinal, 1)
        assert service.run(MARK_READY, person, command, streaming(ALL_THREE)).refusal is None


def stored_series_numbers(engine):
    """The series number of every stored passed-in hand, in the order of the numbers."""
    with engine.connect() as connection:
        return sorted(connection.execute(select(passed_in_hands.c.series_number)).scalars())


def change_sitter(service, transactions, table_id, seat):
    """The one on `seat` stands up and Dora takes the chair."""
    leaver = actor_at(read(transactions, table_id), seat)
    assert service.run(STAND_UP, leaver, StandUp("command-stand", table_id), streaming()).refusal is None
    service.sit(DORA, SitDown("command-dora", table_id, seat), streaming())


@pytest.mark.parametrize("series_length", [6, None], ids=["series-of-six", "no-series-end"])
def test_three_passes_store_who_sat_in_the_hand_and_a_second_service_reads_it(
    service, transactions, database_url, series_length
):
    table_id = seated_table_id(service, BAGUETTE, series_length)

    pass_the_hand_in(service, transactions, table_id)

    engine, _ = restarted(database_url)
    try:
        assert recorded(PostgresTableTransactions(engine), table_id) == (the_first_three(0),)
    finally:
        engine.dispose()


@pytest.mark.parametrize("series_length", [6, None], ids=["series-of-six", "no-series-end"])
def test_each_passed_in_hand_holds_the_number_of_games_finished_before_it_in_the_order_passed(
    service, transactions, stored, series_length
):
    table_id = seated_table_id(service, BAGUETTE, series_length)
    pass_the_hand_in(service, transactions, table_id)
    deal_next(service, table_id)
    pass_the_hand_in(service, transactions, table_id)
    deal_next(service, table_id)
    play_a_game(service, transactions, stored, table_id)
    weiter(service, table_id)
    deal_next(service, table_id)

    pass_the_hand_in(service, transactions, table_id)

    assert recorded(transactions, table_id) == (the_first_three(0), the_first_three(0), the_first_three(1))


@pytest.mark.parametrize("series_length", [6, None], ids=["series-of-six", "no-series-end"])
def test_a_chair_that_changes_hands_between_two_passed_in_hands_is_named_by_who_sat_in_each(
    service, transactions, series_length
):
    table_id = seated_table_id(service, BAGUETTE, series_length)
    pass_the_hand_in(service, transactions, table_id)

    change_sitter(service, transactions, table_id, 3)
    pass_the_hand_in(service, transactions, table_id)

    assert recorded(transactions, table_id) == (the_first_three(0), with_dora_at(3, 0))


def test_a_chair_left_and_taken_during_the_auction_names_who_sits_when_the_hand_ends(service, transactions):
    table_id = seated_table_id(service, BAGUETTE)
    pass_on(service, transactions, table_id, Position.MIDDLEHAND)
    seat = seat_on(read(transactions, table_id), Position.REARHAND)

    change_sitter(service, transactions, table_id, seat)
    pass_on(service, transactions, table_id, Position.REARHAND)
    pass_on(service, transactions, table_id, Position.FOREHAND)

    assert recorded(transactions, table_id) == (with_dora_at(seat, 0),)


def test_an_agents_seat_is_stored_with_its_account_and_kind(service, transactions):
    table_id = seated_table(service, options=BAGUETTE, people=(SEATED[1], MOZART)).value

    pass_the_hand_in(service, transactions, table_id)

    assert recorded(transactions, table_id) == (
        PassedInHand(
            ("account-anna", "account-ben", "account-mozart"),
            ("Anna", "Ben", "Mozart"),
            (OccupantKind.PERSON, OccupantKind.PERSON, OccupantKind.AGENT),
            0,
        ),
    )


def say_forehands_pass_ahead(service, transactions, table_id):
    record = read(transactions, table_id)
    forehand = actor_at(record, seat_on(record, Position.FOREHAND))
    command = AuctionPlanCommand("pass-ahead", table_id, PassAhead())
    assert service.run(AUCTION_PLAN, forehand, command, streaming()).refusal is None


@pytest.mark.parametrize("series_length", [6, None], ids=["series-of-six", "no-series-end"])
def test_a_third_pass_said_ahead_stores_one_hand(service, transactions, series_length):
    table_id = seated_table_id(service, BAGUETTE, series_length)
    say_forehands_pass_ahead(service, transactions, table_id)

    pass_on(service, transactions, table_id, Position.MIDDLEHAND)
    pass_on(service, transactions, table_id, Position.REARHAND)

    assert read(transactions, table_id).hand is None
    assert recorded(transactions, table_id) == (the_first_three(0),)


def test_the_third_pass_sent_twice_at_once_stores_one_hand(service, transactions):
    table_id = seated_table_id(service, BAGUETTE)
    pass_on(service, transactions, table_id, Position.MIDDLEHAND)
    pass_on(service, transactions, table_id, Position.REARHAND)
    record = read(transactions, table_id)
    forehand = actor_at(record, seat_on(record, Position.FOREHAND))
    command = pass_command(record, table_id)
    racing = TableService(BothReadBeforeEitherWrites(transactions, 2))

    def send():
        return racing.run(AUCTION_STEP, forehand, command, streaming()).refusal

    assert race(send, send) == {"first": None, "second": None}
    assert recorded(transactions, table_id) == (the_first_three(0),)


def test_a_hand_aborted_in_its_auction_stores_nothing(service, transactions):
    table_id = seated_table_id(service, BAGUETTE)
    pass_on(service, transactions, table_id, Position.MIDDLEHAND)
    service.run(STAND_UP, SEATED[2], StandUp("command-stand", table_id), streaming())

    for person in (OPENER, SEATED[1]):
        command = AbortVoteCommand(f"abort-{person.display_name}", table_id)
        assert service.run(AGREE_TO_ABORT, person, command, streaming()).refusal is None

    assert read(transactions, table_id).hand is None
    assert recorded(transactions, table_id) == ()


@pytest.mark.parametrize("baguette", [BaguetteOptions(), None], ids=["variant-on", "variant-off"])
@pytest.mark.parametrize("series_length", [6, None], ids=["series-of-six", "no-series-end"])
def test_three_passes_that_start_a_ramsch_store_no_hand_and_the_ramsch_one_list_entry(
    service, transactions, stored, series_length, baguette
):
    table_id = seated_table_id(service, TableOptions(ramsch=RAMSCH, baguette=baguette), series_length)
    pass_the_hand_in(service, transactions, table_id)
    ramsch = StoredHand(service, transactions, stored, table_id)
    ramsch.actors = {position: PEOPLE[seat] for seat, position in positions_from(ramsch.record.dealer).items()}

    ramsch.play_ramsch(30)

    assert recorded(transactions, table_id) == ()
    assert [type(entry) for entry in read(transactions, table_id).game_list] == [RamschEntry]


def test_a_table_with_ramsch_only_after_bock_rounds_stores_the_hand_it_passes_in(service, transactions):
    options = TableOptions(
        bock=BockOptions(frozenset({BockTrigger.RE}), BockOverlap.APPEND),
        ramsch=replace(RAMSCH, occasion=RamschOccasion.BOCK_ROUNDS),
        baguette=BaguetteOptions(),
    )
    table_id = seated_table_id(service, options)

    pass_the_hand_in(service, transactions, table_id)

    assert recorded(transactions, table_id) == (the_first_three(0),)


def play_a_ramsch(service, transactions, stored, table_id):
    ramsch = StoredHand(service, transactions, stored, table_id)
    ramsch.actors = {position: PEOPLE[seat] for seat, position in positions_from(ramsch.record.dealer).items()}
    ramsch.play_ramsch(30)


def abort_the_hand_and_sit_again(service, table_id):
    service.run(STAND_UP, SEATED[2], StandUp("command-stand", table_id), streaming())
    for person in (OPENER, SEATED[1]):
        command = AbortVoteCommand(f"abort-{person.display_name}", table_id)
        assert service.run(AGREE_TO_ABORT, person, command, streaming()).refusal is None
    service.sit(SEATED[2], SitDown("command-back", table_id, 3), streaming())


def totals_of_the_chairs(view):
    return [chair.total for chair in view.chairs]


def test_the_chairs_the_series_end_and_the_ended_table_agree_on_the_baguettes(
    service, transactions, stored, database_url
):
    """Four hands passed in start a Bock round, its end three Ramsch games, then a passed-in and an aborted hand and a
    last passed-in hand: nine hands nobody declared, the aborted one among them counting none.
    """
    options = TableOptions(
        bock=BockOptions(frozenset({BockTrigger.PASSED_IN}), BockOverlap.IGNORE),
        ramsch=replace(RAMSCH, occasion=RamschOccasion.BOCK_ROUNDS),
        baguette=BaguetteOptions(),
    )
    table_id = seated_table_id(service, options, series_length=12)
    for _ in range(4):
        pass_the_hand_in(service, transactions, table_id)
        deal_next(service, table_id)
    for ordinal in (1, 2, 3):
        play_a_ramsch(service, transactions, stored, table_id)
        weiter(service, table_id, ordinal)
        deal_next(service, table_id)
    pass_the_hand_in(service, transactions, table_id)
    deal_next(service, table_id)
    abort_the_hand_and_sit_again(service, table_id)
    record = read(transactions, table_id)
    ramsches = [sum(scores) for scores in zip(*(entry.seat_scores for entry in record.game_list), strict=True)]
    assert (len(record.game_list), len(record.passed_in_hands)) == (3, 5)
    assert totals_of_the_chairs(service.view(OPENER, table_id, streaming(ALL_THREE))) == ramsches

    pass_the_hand_in(service, transactions, table_id)

    expected = [total - 50 for total in ramsches]
    assert totals_of_the_chairs(service.view(OPENER, table_id, streaming(ALL_THREE))) == expected
    for seat, person in PEOPLE.items():
        command = SeriesEndCommand(f"end-{seat}", table_id)
        assert service.run(AGREE_TO_END_SERIES, person, command, streaming(ALL_THREE)).refusal is None
    over = service.view(OPENER, table_id, streaming(ALL_THREE))
    standings = over.series.standings
    ended_at(transactions, TableId(table_id), Ending.stopped())
    engine, second = restarted(database_url)
    try:
        ended = second.view(OPENER, table_id, streaming()).ended
    finally:
        engine.dispose()

    assert totals_of_the_chairs(over) == expected
    by_seat = sorted(standings, key=attrgetter("seat"))
    assert [each.total for each in by_seat] == expected
    assert (ended.standings, ended.game_count) == (standings, 3)


def test_the_next_series_starts_with_no_hand_and_the_series_before_keeps_its_rows(
    service, transactions, stored, engine
):
    table_id = seated_table_id(service, BAGUETTE, 6)
    pass_the_hand_in(service, transactions, table_id)
    deal_next(service, table_id)
    play_a_game(service, transactions, stored, table_id)
    for seat, person in PEOPLE.items():
        command = SeriesEndCommand(f"end-{seat}", table_id)
        assert service.run(AGREE_TO_END_SERIES, person, command, streaming(ALL_THREE)).refusal is None
    tap_all(service, table_id)
    deal_next(service, table_id)

    assert recorded(transactions, table_id) == ()
    assert stored_series_numbers(engine) == [1]

    pass_the_hand_in(service, transactions, table_id)

    assert recorded(transactions, table_id) == (the_first_three(0),)
    assert stored_series_numbers(engine) == [1, 2]


@pytest.mark.parametrize("series_length", [6, None], ids=["series-of-six", "no-series-end"])
def test_a_table_without_the_variant_stores_no_hand(service, transactions, engine, series_length):
    table_id = seated_table_id(service, TableOptions(), series_length)
    pass_the_hand_in(service, transactions, table_id)
    deal_next(service, table_id)
    change_sitter(service, transactions, table_id, 3)
    say_forehands_pass_ahead(service, transactions, table_id)

    pass_on(service, transactions, table_id, Position.MIDDLEHAND)
    pass_on(service, transactions, table_id, Position.REARHAND)

    assert read(transactions, table_id).hand is None
    assert recorded(transactions, table_id) == ()
    assert stored_series_numbers(engine) == []
