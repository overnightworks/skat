import threading
from dataclasses import replace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from skat.engine.cards import DECK
from skat.engine.deal import Position
from skat.engine.declaration import Announcement
from skat.engine.tricks import CardPlayed, PlayRefusal
from skat.store.hand_log import StepKind
from skat.store.migrate import create_store_engine
from skat.store.schema import StepLogRewrittenError
from skat.store.tables import PostgresTableTransactions
from skat.table.game_list import GameEnding
from skat.table.hand_state import playing_of
from skat.table.playing import (
    AGREE_TO_GIVE_UP,
    DECLINE_GIVE_UP,
    GIVE_UP,
    PLAY_OPEN,
    SHORTEN,
    THROW_DOWN,
    AgreeToGiveUpCommand,
    DeclineGiveUpCommand,
    GiveUpCommand,
    PlayOpenCommand,
    ShortenCommand,
    ThrowDownCommand,
)
from skat.table.records import CreateTable, GiveUpAsked, GiveUpOptions, Refusal, ShorteningAsked, TableOptions
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.faulty_tables import (
    WAIT_DEADLINE_SECONDS,
    BothReadBeforeEitherWrites,
    FaultyTableTransactions,
    HoldsTheRowLock,
)
from tests.support.played_game import CARDS_IN_A_GAME, OFFERS
from tests.support.stored_game import (
    a_step_appended,
    card_id,
    count_rows,
    count_steps_of_kind,
    next_deals,
    nobody_connected,
    person,
    seated_game,
)
from tests.support.table_rows import WorkInAThread, wait_until_a_session_waits_for_a_lock

pytestmark = pytest.mark.integration


# After nine tricks the declarer of the stored game can take no trick of the tenth.
NINE_TRICKS_PLAYED = 27


@pytest.fixture
def game(service, transactions, stored):
    return seated_game(service, transactions, stored)


def test_the_cards_read_back_in_the_order_they_were_played(game):
    expected = []
    for number in range(1, 4):
        position, card = game.legal_card()
        expected.append(CardPlayed(position, card))
        game.send(position, card, command_id=card_id(number))

    assert game.plays == tuple(expected)


def test_a_played_card_keeps_the_dealt_hand_as_dealt(game):
    before = game.record.hand

    game.play_legally(1)

    assert game.record.hand == before


def test_a_card_after_the_thirtieth_is_refused_as_no_hand_and_leaves_no_row(game, engine):
    game.play_legally(CARDS_IN_A_GAME)
    before = game.record

    result = game.send(Position.FOREHAND, DECK[0], command_id="card-last")

    assert result.refusal == Refusal.NO_HAND
    assert count_steps_of_kind(engine, StepKind.CARD) == 0
    assert game.record == before


def test_a_retry_stores_no_second_row_and_no_second_version(game, engine):
    position, card = game.legal_card()
    version = game.record.version
    first = game.send(position, card, command_id=card_id(1), version=version)

    again = game.send(position, card, command_id=card_id(1), version=version)

    assert again == first
    assert count_steps_of_kind(engine, StepKind.CARD) == 1
    assert game.record.version == version + 1


def _assert_the_receipt_keeps(game, engine, position, card, refusal):
    first = game.send(position, card, command_id=card_id(1))
    again = game.send(position, card, command_id=card_id(1))

    assert first.refusal.value == refusal.value
    assert again.refusal.value == refusal.value
    with engine.connect() as connection:
        token = connection.execute(
            text("SELECT refusal FROM receipts WHERE command_id = :command_id"), {"command_id": card_id(1)}
        ).scalar_one()
    assert token == refusal.value


def test_a_card_out_of_turn_keeps_its_token_in_the_receipt_for_a_retry(game, engine):
    position, card = game.legal_card()
    other_seat = next(each for each in Position if each is not position)

    _assert_the_receipt_keeps(game, engine, other_seat, card, PlayRefusal.NOT_YOUR_TURN)


def test_a_card_not_held_keeps_its_token_in_the_receipt_for_a_retry(game, engine):
    position, _ = game.legal_card()

    _assert_the_receipt_keeps(game, engine, position, game.record.hand.skat[0], PlayRefusal.NOT_IN_HAND)


def test_two_cards_at_once_store_exactly_one_row_and_name_the_loser_stale(game, engine, transactions):
    position, card = game.legal_card()
    version = game.record.version
    racing = TableService(BothReadBeforeEitherWrites(transactions, 2))
    results: list[object] = []

    def request(command_id):
        results.append(game.send(position, card, command_id=command_id, version=version, service=racing))

    threads = [threading.Thread(target=request, args=(name,)) for name in (card_id(1), card_id(2))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert count_steps_of_kind(engine, StepKind.CARD) == 1
    assert sorted(str(result.refusal) for result in results) == sorted([str(None), str(Refusal.STALE_VERSION)])


def test_a_restart_reads_the_identical_cards_and_play_continues(game, database_url, stored):
    game.play_legally(1)
    next_position, next_card = game.legal_card()

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.plays == game.plays
        result = game.send(next_position, next_card, command_id=card_id(2), service=TableService(restarted))
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    assert len(game.plays) == 2


@pytest.mark.parametrize(
    ("command_type", "kind"),
    [
        pytest.param(GiveUpCommand, GIVE_UP, id="give-up"),
        pytest.param(ThrowDownCommand, THROW_DOWN, id="throw-down"),
    ],
)
def test_an_early_end_stores_its_entry_drops_cards_and_a_new_service_replays_the_receipt(
    game, engine, database_url, command_type, kind
):
    game.play_legally(4)
    command = command_type(command_id="early-end", table_id=game.table_id, version=game.record.version)
    declarer = game.actors[Position.MIDDLEHAND]

    first = game.service.run(kind, declarer, command, nobody_connected())

    assert first.refusal is None
    pause = next_deals(engine)
    assert len(pause) == 1
    for hand_table in ("hand_cards", "hand_steps"):
        assert count_rows(engine, hand_table) == 0
    assert game.record.hand is None
    assert len(game.record.game_list) == 1
    restarted_engine = create_store_engine(database_url)
    try:
        again = TableService(PostgresTableTransactions(restarted_engine)).run(
            kind, declarer, command, nobody_connected()
        )
    finally:
        restarted_engine.dispose()
    assert (again.view, again.refusal) == (first.view, first.refusal)
    assert next_deals(engine) == pause
    assert len(game.record.game_list) == 1


def asked_with_eight_cards(game):
    """The declarer asks to give up once he holds eight cards."""
    while len(playing_of(game.record).hands[Position.MIDDLEHAND]) > 8:
        game.play_legally(1, start=len(game.plays) + 1)
    command = GiveUpCommand(command_id="ask", table_id=game.table_id, version=game.record.version)
    result = game.service.run(GIVE_UP, game.actors[Position.MIDDLEHAND], command, streaming())
    assert result.refusal is None


def stored_request(engine):
    with engine.connect() as connection:
        return tuple(connection.execute(text("SELECT give_up_asked_by, give_up_declined_by FROM hands")).one())


def test_an_unanswered_request_and_a_no_are_read_back_by_a_new_service_and_a_yes_after_that_ends_the_game(
    game, engine, database_url, stored
):
    asked_with_eight_cards(game)
    assert stored_request(engine) == ("middlehand", None)
    no = DeclineGiveUpCommand(command_id="no", table_id=game.table_id, version=game.record.version)
    game.service.run(DECLINE_GIVE_UP, game.actors[Position.FOREHAND], no, streaming())
    assert stored_request(engine) == ("middlehand", "forehand")

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.give_up == GiveUpAsked(Position.MIDDLEHAND, Position.FOREHAND)
        yes = AgreeToGiveUpCommand(command_id="yes", table_id=game.table_id, version=game.record.version)
        result = TableService(restarted).run(AGREE_TO_GIVE_UP, game.actors[Position.REARHAND], yes, streaming())
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    assert game.record.hand is None
    assert len(game.record.game_list) == 1
    assert stored_request(engine) == (None, None)


def test_an_opponents_give_up_at_a_table_whose_partner_must_agree_is_read_back_and_the_partners_yes_ends_the_game(
    service, transactions, engine, database_url, stored
):
    game = seated_game(service, transactions, stored, TableOptions(give_up=GiveUpOptions(partner_agrees=True)))
    ask = GiveUpCommand(command_id="ask", table_id=game.table_id, version=game.record.version)
    asked = game.service.run(GIVE_UP, game.actors[Position.FOREHAND], ask, streaming())
    assert asked.refusal is None
    assert stored_request(engine) == ("forehand", None)

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.give_up == GiveUpAsked(Position.FOREHAND)
        yes = AgreeToGiveUpCommand(command_id="yes", table_id=game.table_id, version=game.record.version)
        result = TableService(restarted).run(AGREE_TO_GIVE_UP, game.actors[Position.REARHAND], yes, streaming())
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    assert game.record.hand is None
    (entry,) = game.record.game_list
    assert (entry.won, entry.ending) == (True, GameEnding.GIVEN_UP)
    assert (entry.game_value, entry.settled_value, entry.score, entry.declarer_points) == (30, 30, 30, 120)
    assert entry.seat_accounts[entry.ended_by_seat - 1] == game.actors[Position.FOREHAND].account_id
    assert stored_request(engine) == (None, None)


def stored_shortening(engine):
    with engine.connect() as connection:
        return tuple(
            connection.execute(
                text("SELECT give_up_asked_by, give_up_claim, give_up_agreed_by, shortening_refused_by FROM hands")
            ).one()
        )


def shorten_with(game, claim=Announcement.SCHNEIDER):
    command = ShortenCommand(command_id="shorten", table_id=game.table_id, version=game.record.version, claim=claim)
    result = game.service.run(SHORTEN, game.actors[Position.MIDDLEHAND], command, streaming())
    assert result.refusal is None


def test_an_unanswered_shortening_and_a_yes_are_read_back_by_a_new_service_and_the_second_yes_ends_the_game(
    game, engine, database_url, stored
):
    shorten_with(game)
    first = AgreeToGiveUpCommand(command_id="first-yes", table_id=game.table_id, version=game.record.version)
    game.service.run(AGREE_TO_GIVE_UP, game.actors[Position.FOREHAND], first, streaming())
    assert stored_shortening(engine) == ("middlehand", "schneider", "forehand", None)

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.give_up == ShorteningAsked(
            Position.MIDDLEHAND, Announcement.SCHNEIDER, Position.FOREHAND
        )
        second = AgreeToGiveUpCommand(command_id="second-yes", table_id=game.table_id, version=game.record.version)
        result = TableService(restarted).run(AGREE_TO_GIVE_UP, game.actors[Position.REARHAND], second, streaming())
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    assert game.record.hand is None
    (entry,) = game.record.game_list
    assert (entry.won, entry.ending, entry.ended_by_seat) == (True, GameEnding.SHORTENED, entry.declarer_seat)
    assert stored_shortening(engine) == (None, None, None, None)


def test_a_no_keeps_the_cards_open_across_a_restart_until_the_hand_ends(game, engine, database_url, stored):
    shorten_with(game, Announcement.NONE)
    no = DeclineGiveUpCommand(command_id="no", table_id=game.table_id, version=game.record.version)
    game.service.run(DECLINE_GIVE_UP, game.actors[Position.REARHAND], no, streaming())
    assert stored_shortening(engine) == (None, None, None, "rearhand")

    game.play_legally(1)

    assert stored_shortening(engine) == (None, None, None, "rearhand")
    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.shortening_refused_by is Position.REARHAND
        command = ThrowDownCommand(command_id="throw", table_id=game.table_id, version=game.record.version)
        result = TableService(restarted).run(THROW_DOWN, game.actors[Position.MIDDLEHAND], command, streaming())
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    assert stored_shortening(engine) == (None, None, None, None)


def stored_open_play(engine):
    with engine.connect() as connection:
        return tuple(connection.execute(text("SELECT give_up_asked_by, give_up_open FROM hands")).one())


def test_a_wrong_open_play_waits_for_the_declarer_across_a_restart_and_refuses_a_throw_down(
    game, engine, database_url, stored
):
    command = PlayOpenCommand(command_id="open", table_id=game.table_id, version=game.record.version)
    asked = game.service.run(PLAY_OPEN, game.actors[Position.FOREHAND], command, streaming())
    assert asked.refusal is None
    assert stored_open_play(engine) == ("forehand", True)

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.give_up == GiveUpAsked(Position.FOREHAND, open_play=True)
        throw = ThrowDownCommand(command_id="throw", table_id=game.table_id, version=game.record.version)
        refused = TableService(restarted).run(THROW_DOWN, game.actors[Position.MIDDLEHAND], throw, streaming())
    finally:
        restarted_engine.dispose()

    assert refused.refusal == Refusal.REQUEST_PENDING
    assert stored_open_play(engine) == ("forehand", True)


def test_an_open_play_in_flight_blocks_reads_of_its_table_until_it_commits_and_reads_of_no_other_table(
    game, engine, transactions, stored, service
):
    other_table = service.create(person("Dana"), CreateTable(command_id="command-other")).id
    holding = HoldsTheRowLock(transactions)
    command = PlayOpenCommand(command_id="open", table_id=game.table_id, version=game.record.version)
    playing = WorkInAThread(
        lambda: TableService(holding).run(PLAY_OPEN, game.actors[Position.FOREHAND], command, streaming())
    )
    playing.start()
    assert holding.held.wait(WAIT_DEADLINE_SECONDS)

    assert stored(transactions, other_table).id.value == other_table
    reading = WorkInAThread(lambda: stored(transactions, game.table_id))
    reading.start()
    wait_until_a_session_waits_for_a_lock(engine, reading)
    holding.release.set()
    playing.join()
    reading.join()

    assert reading.outcome[0].progress.give_up == GiveUpAsked(Position.FOREHAND, open_play=True)


def test_the_declarers_yes_after_a_restart_writes_the_game_as_played_open_by_the_asking_opponent(
    game, engine, database_url, stored
):
    command = PlayOpenCommand(command_id="open", table_id=game.table_id, version=game.record.version)
    game.service.run(PLAY_OPEN, game.actors[Position.FOREHAND], command, streaming())

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        yes = AgreeToGiveUpCommand(command_id="yes", table_id=game.table_id, version=game.record.version)
        result = TableService(restarted).run(AGREE_TO_GIVE_UP, game.actors[Position.MIDDLEHAND], yes, streaming())
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    (entry,) = game.record.game_list
    assert (entry.ending, entry.ended_by_seat) == (GameEnding.PLAYED_OPEN, seat_of(game, Position.FOREHAND))
    assert stored_open_play(engine) == (None, False)


def test_the_declarers_no_keeps_the_opponents_cards_open_across_a_restart_until_the_hand_ends(
    game, engine, database_url, stored
):
    command = PlayOpenCommand(command_id="open", table_id=game.table_id, version=game.record.version)
    game.service.run(PLAY_OPEN, game.actors[Position.REARHAND], command, streaming())
    no = DeclineGiveUpCommand(command_id="no", table_id=game.table_id, version=game.record.version)
    game.service.run(DECLINE_GIVE_UP, game.actors[Position.MIDDLEHAND], no, streaming())
    game.play_legally(1)

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.played_open == {Position.REARHAND}
        throw = ThrowDownCommand(command_id="throw", table_id=game.table_id, version=game.record.version)
        result = TableService(restarted).run(THROW_DOWN, game.actors[Position.MIDDLEHAND], throw, streaming())
    finally:
        restarted_engine.dispose()

    assert result.refusal is None
    with engine.connect() as connection:
        assert connection.execute(text("SELECT played_open FROM hands")).scalar_one() == []


def test_a_game_the_check_ends_joins_the_list_as_played_open_by_the_opponent(game):
    game.play_legally(NINE_TRICKS_PLAYED)
    command = PlayOpenCommand(command_id="open", table_id=game.table_id, version=game.record.version)

    result = game.service.run(PLAY_OPEN, game.actors[Position.FOREHAND], command, streaming())

    assert result.refusal is None
    (entry,) = game.record.game_list
    assert (entry.ending, entry.ended_by_seat) == (GameEnding.PLAYED_OPEN, seat_of(game, Position.FOREHAND))


def test_a_card_clears_the_stored_request(game, engine):
    asked_with_eight_cards(game)

    game.play_legally(1, start=len(game.plays) + 1)

    assert game.record.progress.give_up is None
    assert stored_request(engine) == (None, None)


def race(*requests):
    """Runs each request on a thread of its own and returns their results in the order given."""
    results = [None] * len(requests)

    def run(index, request):
        results[index] = request()

    threads = [threading.Thread(target=run, args=(index, request)) for index, request in enumerate(requests)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return results


def seat_of(game, position):
    """The seat whose chair holds the account that plays the position."""
    account_id = game.actors[position].account_id
    return next(chair.seat for chair in game.record.chairs if chair.occupant.account_id == account_id)


def test_two_yes_answers_at_once_write_one_entry_naming_the_asker_and_the_loser_finds_no_hand(game, transactions):
    asked_with_eight_cards(game)
    racing = TableService(BothReadBeforeEitherWrites(transactions, 2))
    version = game.record.version

    def agree(position, command_id):
        command = AgreeToGiveUpCommand(command_id=command_id, table_id=game.table_id, version=version)
        return lambda: racing.run(AGREE_TO_GIVE_UP, game.actors[position], command, streaming())

    results = race(agree(Position.FOREHAND, "yes-forehand"), agree(Position.REARHAND, "yes-rearhand"))

    assert sorted(str(result.refusal) for result in results) == sorted([str(None), str(Refusal.NO_HAND)])
    assert [(entry.ending, entry.ended_by_seat) for entry in game.record.game_list] == [
        (GameEnding.GIVEN_UP, seat_of(game, Position.MIDDLEHAND))
    ]


def test_a_card_and_a_give_up_at_once_commit_only_the_winner_and_its_ending_matches_the_one_entry(
    game, engine, transactions
):
    position, card = game.legal_card()
    racing = TableService(BothReadBeforeEitherWrites(transactions, 2))
    version = game.record.version
    command = GiveUpCommand(command_id="give-up", table_id=game.table_id, version=version)

    card_result, give_up_result = race(
        lambda: game.send(position, card, command_id=card_id(1), version=version, service=racing),
        lambda: racing.run(GIVE_UP, game.actors[Position.MIDDLEHAND], command, streaming()),
    )

    committed = (
        card_result.refusal,
        give_up_result.refusal,
        [(entry.ending, entry.ended_by_seat) for entry in game.record.game_list],
        count_steps_of_kind(engine, StepKind.CARD),
        game.record.version - version,
    )
    declarer_seat = seat_of(game, Position.MIDDLEHAND)
    assert committed in [
        (Refusal.NO_HAND, None, [(GameEnding.GIVEN_UP, declarer_seat)], 0, 1),
        (None, Refusal.STALE_VERSION, [], 1, 1),
    ]


def test_a_failure_inside_the_command_stores_no_row_no_version_and_no_receipt(game, engine, transactions):
    before = game.record
    position, card = game.legal_card()
    failing = TableService(FaultyTableTransactions(transactions, save_failure=ConnectionError("lost")))
    command_id = card_id(1)

    with pytest.raises(ConnectionError):
        game.send(position, card, command_id=command_id, service=failing)

    assert game.record == before
    assert count_steps_of_kind(engine, StepKind.CARD) == 0
    with engine.connect() as connection:
        receipts = connection.execute(
            text("SELECT count(*) FROM receipts WHERE command_id = :command_id"), {"command_id": card_id(1)}
        ).scalar_one()
    assert receipts == 0


def _rewrite(transactions, record, plays):
    rewritten = replace(record, version=record.version + 1, progress=replace(record.progress, plays=plays))
    with transactions.begin() as transaction:
        transaction.save_table(rewritten, played_at=None)


def test_cards_that_rewrite_a_stored_card_raise_and_change_nothing(game, transactions):
    game.play_legally(1)
    before = game.record
    position, _ = game.legal_card()
    other_play = (CardPlayed(position, before.hand.skat[0]),)

    with pytest.raises(StepLogRewrittenError):
        _rewrite(transactions, before, other_play)

    assert game.record == before


def test_cards_shorter_than_the_stored_ones_raise_and_change_nothing(game, transactions):
    game.play_legally(1)
    before = game.record
    no_plays: tuple[CardPlayed, ...] = ()

    with pytest.raises(StepLogRewrittenError):
        _rewrite(transactions, before, no_plays)

    assert game.record == before


def test_the_same_card_stored_twice_raises_on_the_unique_key(game, transactions):
    game.play_legally(1)
    before = game.record
    first = before.progress.plays[0]
    repeated = (first, CardPlayed(Position.MIDDLEHAND, first.card))

    with pytest.raises(IntegrityError):
        _rewrite(transactions, before, repeated)

    assert game.record == before


def test_a_stored_log_the_engine_refuses_raises_at_the_next_command(game, engine):
    position, card = game.legal_card()
    wrong_seat = Position.REARHAND if position is not Position.REARHAND else Position.FOREHAND
    a_step_appended(engine, game.table_id, StepKind.CARD, position=wrong_seat.name.lower(), suit="hearts", rank="ace")

    command_id = card_id(1)

    with pytest.raises(ValueError, match="impossible card log"):
        game.send(position, card, command_id=command_id)


@pytest.fixture
def offering_game(service, transactions, stored):
    return seated_game(service, transactions, stored, OFFERS)


def stored_offer(engine):
    with engine.connect() as connection:
        return tuple(
            connection.execute(text("SELECT give_up_asked_by, give_up_offer, give_up_demanded FROM hands")).one()
        )


def test_an_offer_waits_for_the_declarer_across_a_restart_and_his_refusal_demands_schneider_for_the_rest_of_the_game(
    offering_game, engine, database_url, stored
):
    game = offering_game
    command = GiveUpCommand(command_id="give-up", table_id=game.table_id, version=game.record.version)
    assert game.service.run(GIVE_UP, game.actors[Position.FOREHAND], command, streaming()).refusal is None
    assert stored_offer(engine) == ("forehand", True, "none")

    restarted_engine = create_store_engine(database_url)
    try:
        restarted = PostgresTableTransactions(restarted_engine)
        assert stored(restarted, game.table_id).progress.give_up == GiveUpAsked(Position.FOREHAND, offer=True)
        no = DeclineGiveUpCommand(command_id="no", table_id=game.table_id, version=game.record.version)
        refused = TableService(restarted).run(DECLINE_GIVE_UP, game.actors[Position.MIDDLEHAND], no, streaming())
    finally:
        restarted_engine.dispose()

    assert refused.refusal is None
    assert stored_offer(engine) == (None, False, "schneider")
    game.play_legally(1)
    assert playing_of(game.record).announcement is Announcement.SCHNEIDER
    assert stored_offer(engine) == (None, False, "schneider")
