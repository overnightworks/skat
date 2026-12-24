"""What the export of one person holds, over every place Skat keeps about a person or an agent, on real Postgres."""

import json
from dataclasses import replace

import pytest
from agents.calling import CallOutcome, control_outcome
from sqlalchemy import func, select, text
from webauth.ports import HeldExport, PersonCounts, StoreUnavailableError, Withheld, WithheldReason

from skat.engine.bidding import Bid, Pass
from skat.engine.cards import DECK
from skat.engine.deal import Position
from skat.engine.declaration import Announcement, Declare, PutBack, TakeSkat
from skat.engine.games import GameKind
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer, Word
from skat.engine.tricks import CardPlayed
from skat.store.migrate import create_store_engine
from skat.store.people import (
    ID_COLUMNS,
    NAMES_BESIDE,
    RECEIPT_NAMES,
    SENT_AWAY_PAYLOAD,
    TABLE_NAMES,
    SkatPersonHoldings,
    find_person,
)
from skat.store.person_export import export_of as export_from
from skat.store.schema import RANK_TEXT, SUIT_TEXT, accounts, hand_cards
from skat.store.tables import PostgresTableTransactions
from skat.table.auction import apply_step
from skat.table.game_list import GameEnding
from skat.table.records import (
    HandProgress,
    NoWordSaid,
    Occupant,
    OccupantKind,
    Refusal,
    Series,
    TableId,
    TableOptions,
)
from skat.table.rules import CREATE_TABLE_COMMAND, SIT_DOWN_COMMAND, seat_of, with_occupant
from skat.table.send_away import SEND_AWAY_COMMAND
from tests.support.faulty_tables import HANG_DEADLINE_SECONDS
from tests.support.played_game import (
    a_game_cards,
    a_listed_game,
    a_ramsch_entry,
    an_end_proposal,
    an_entry,
    asked_by_an_opponent,
    asked_by_the_declarer,
    asked_to_shorten,
    between_games,
    declared_herz_hand,
    table_in,
)
from tests.support.seated_tables import a_table
from tests.support.seeded_people import (
    AGENTS,
    ANNA,
    ANNAS_INVITATION,
    ANNAS_PUSH_ADDRESS,
    ANNAS_PUSH_KEYS,
    AT,
    BACH,
    BENEDIKT,
    CLEOPATRA,
    CLOSED,
    HAYDN,
    LEFT,
    LISZT,
    MOZART,
    MOZART_USERNAME,
    MOZARTS,
    MOZARTS_INVITATION,
    MOZARTS_OWNER,
    NAMESAKE,
    NAMESAKES,
    OPENED,
    RUNNING,
    SERIES,
    end_the_running_hand,
    scene_of_a_running_hand,
    seed_people,
    store_record,
)
from tests.support.table_rows import WorkInAThread, statements_of

pytestmark = pytest.mark.integration

BUSY = control_outcome(CallOutcome.BUSY).value


def cards(*positions_in_the_deck):
    return [{"suit": SUIT_TEXT[DECK[at].suit], "rank": RANK_TEXT[DECK[at].rank]} for at in positions_in_the_deck]


def card(at):
    return cards(at)[0]


def others(kind, count):
    return Withheld(kind, count, WithheldReason.OTHERS)


def secret(kind, count):
    return Withheld(kind, count, WithheldReason.SECRET)


ANNAS_DATA = {
    "account": {"username": "Anna", "role": "user", "kind": "person"},
    "rule_sets": [
        {
            "name": "Annas Runde",
            "options": {
                "show_running_points": True,
                "give_up_partner_agrees": False,
                "give_up_any_time": False,
                "give_up_refusing_costs_schneider": False,
            },
        }
    ],
    "push_subscriptions": [{"language": "de", "stored_on": "2026-11-30"}],
    "auction_plans": [{"table": RUNNING, "seat": 1, "kind": "limit", "value": 24, "mode": "ask"}],
    "receipts": [
        {"command": CREATE_TABLE_COMMAND, "table": RUNNING, "payload": "{}"},
        {"command": SIT_DOWN_COMMAND, "table": AGENTS, "refusal": Refusal.SEAT_TAKEN.value, "payload": f"{AGENTS}:1"},
        {"command": SEND_AWAY_COMMAND, "table": AGENTS},
    ],
    "chairs": [
        {
            "table": RUNNING,
            "seat": 1,
            "seated": True,
            "name": "Anna",
            "turn_state": {"thinking": True, "stated_at": AT},
            "continues": True,
        },
        {"table": SERIES, "seat": 2, "seated": True, "name": "Anna"},
        {"table": LEFT, "seat": 1, "seated": False, "left_in_hand": True, "former_holder_name": "Anna"},
        {
            "table": AGENTS,
            "seat": 1,
            "seated": False,
            "turn_state": {"stopped": "quota", "thinking": False, "stated_at": AT},
            "continues": True,
            "keep_days": 7,
        },
        {"table": AGENTS, "seat": 2, "seated": False, "my_agent": True},
    ],
    "chair_holds": [{"table": RUNNING, "due_at": AT}],
    "invitations": [
        {"table": SERIES, "as_inviter": True, "outcome": BUSY, "ended_at": AT},
        {"table": AGENTS, "as_owner": True, "expires_at": AT},
    ],
    "tables": [
        {"table": RUNNING, "opened": True, "closed": False, "opener_name": "Anna"},
        {"table": OPENED, "opened": True, "closed": False, "opener_name": "Anna"},
        {"table": CLOSED, "opened": False, "closed": True, "closed_by_name": "Anna"},
    ],
    "passed_in_hands": [{"table": SERIES, "series": 1, "after_game": 1, "seat": 2, "name": "Anna"}],
    "hands": [
        {
            "table": RUNNING,
            "seat": 1,
            "cards": cards(*range(10, 20)),
            "steps": [
                {"kind": "bid", "value": 18},
                {"kind": "declare", "game": "herz", "hand": True, "ouvert": False, "announcement": "none"},
                {"kind": "word", "word": "re"},
                {"kind": "card", **card(16)},
            ],
            "answers": ["asked-to-give-up", "voted-to-abort"],
            "nudged": [3],
        },
        {"table": SERIES, "seat": 2, "answers": ["agreed-to-series-end"]},
    ],
    "games": [
        {
            "table": SERIES,
            "series": 1,
            "number": 1,
            "finished_at": AT,
            "seat": 2,
            "name": "Anna",
            "kind": "declared",
            "cards": cards(*range(10, 20)),
            "put_away": cards(30, 31),
            "plays": [{"trick": trick + 1, "place": 2, **card(10 + trick)} for trick in range(10)],
            "declarer": {
                "game": "kreuz",
                "hand": False,
                "ouvert": False,
                "announcement": "none",
                "schneider": False,
                "schwarz": False,
                "matadors_mit": True,
                "matadors_count": 2,
                "won": True,
                "bid": 18,
                "game_value": 36,
                "settled_value": 36,
                "score": 36,
                "declarer_points": 78,
                "bock_factor": 1,
                "ending": "played-out",
                "demanded": "none",
            },
        },
        {
            "table": SERIES,
            "series": 1,
            "number": 2,
            "finished_at": AT,
            "seat": 2,
            "name": "Anna",
            "kind": "ramsch",
            "points": 40,
            "score": 0,
        },
    ],
}
# What another account is named by in her rows: the send-away's agent and the seat's holder in her receipts (2), the
# chairs of Benedikt and of her agent Haydn (2), Bach in the call that ended, which stores no owner, and Liszt and
# Benedikt in the open one (3).
ANNAS_WITHHELD = (
    others("other_account", 7),
    others("other_receipt", 1),
    secret("push_address", 1),
    secret("invitation_id", 1),
    # The two other seats of her two games and of the hand passed in.
    others("game_seat", 6),
    # Two seats in her running hand, one at the table where only Benedikt voted, three where she left the chair.
    others("hand_seat", 6),
    # The two running hands and her declared game, which alone stores its cards.
    others("skat", 3),
)

MOZARTS_DATA = {
    "account": {"username": MOZART_USERNAME, "role": "user", "kind": "agent"},
    "chairs": [{"table": MOZARTS, "seat": 1, "seated": True, "name": "Mozart", "keep_days": 30}],
    "invitations": [{"table": OPENED, "as_agent": True, "epoch": 3, "expires_at": AT}],
    "games": [
        {
            "table": MOZARTS,
            "series": 1,
            "number": 1,
            "finished_at": AT,
            "seat": 1,
            "name": "Mozart",
            "kind": "declared",
        }
    ],
}
MOZARTS_WITHHELD = (
    others("other_account", 3),
    others("other_receipt", 2),
    secret("invitation_id", 1),
    others("game_seat", 2),
)


def export_of(engine, subject) -> HeldExport:
    return SkatPersonHoldings(engine).export(subject)


def written(held: HeldExport) -> str:
    withheld = [(each.kind, each.count) for each in held.withheld]
    return json.dumps([held.data, withheld], default=str)


@pytest.mark.parametrize(
    ("subject", "data", "withheld", "of_others"),
    [
        pytest.param(
            ANNA,
            ANNAS_DATA,
            ANNAS_WITHHELD,
            (
                BENEDIKT,
                "Benedikt",
                CLEOPATRA,
                "Cleopatra",
                NAMESAKE,
                NAMESAKES,
                HAYDN,
                "Haydn",
                BACH,
                LISZT,
                MOZART,
                "Mozart",
                ANNAS_INVITATION,
                ANNAS_PUSH_ADDRESS,
                *ANNAS_PUSH_KEYS,
            ),
            id="a person",
        ),
        pytest.param(
            MOZART,
            MOZARTS_DATA,
            MOZARTS_WITHHELD,
            (BENEDIKT, "Benedikt", CLEOPATRA, "Cleopatra", MOZARTS_OWNER, ANNA, "Anna", MOZARTS_INVITATION),
            id="an agent shown by another name than its username",
        ),
    ],
)
def test_every_place_that_names_the_subject_is_shown_or_withheld_and_nothing_of_another(
    engine, subject, data, withheld, of_others
):
    seed_people(engine)

    held = export_of(engine, subject)

    assert held == HeldExport(data=data, files=(), withheld=withheld)
    assert [each for each in of_others if each in written(held)] == []


def test_an_unknown_subject_gets_an_empty_export_and_no_account(engine):
    seed_people(engine)
    with engine.connect() as connection:
        before = connection.execute(select(func.count()).select_from(accounts)).scalar_one()

    held = export_of(engine, "subject-nobody")

    assert held == HeldExport(data={}, files=(), withheld=())
    with engine.connect() as connection:
        assert connection.execute(select(func.count()).select_from(accounts)).scalar_one() == before


# The columns of the schema that hold no id and no name of anybody, so the read matches none of them. A column that
# names a person belongs in the read instead.
NAMING_NOBODY = {
    "alembic_version.version_num",
    "accounts.role",
    "accounts.kind",
    "rule_sets.id",
    "rule_sets.name",
    "rule_sets.kontra_sayer",
    "rule_sets.kontra_reach",
    "rule_sets.kontra_deadline",
    "rule_sets.bock_triggers",
    "rule_sets.bock_overlap",
    "rule_sets.ramsch_occasion",
    "rule_sets.ramsch_scoring",
    "rule_sets.ramsch_jungfrau",
    "rule_sets.ramsch_durchmarsch",
    "rule_sets.ramsch_pushing",
    "rule_sets.ramsch_grand_hand",
    "series.table_id",
    "series.kontra_sayer",
    "series.kontra_reach",
    "series.kontra_deadline",
    "series.bock_triggers",
    "series.bock_overlap",
    "series.ramsch_occasion",
    "series.ramsch_scoring",
    "series.ramsch_jungfrau",
    "series.ramsch_durchmarsch",
    "series.ramsch_pushing",
    "series.ramsch_grand_hand",
    "tables.id",
    "tables.end_reason",
    "tables.visibility",
    "tables.style",
    "tables.traceparent",
    "chairs.table_id",
    "chairs.occupant_kind",
    "chairs.turn_state_stopped",
    "chair_holds.table_id",
    "auction_plans.table_id",
    "auction_plans.kind",
    "auction_plans.mode",
    "next_deals.table_id",
    "member_book.table_id",
    "member_book.invitation_id",
    "member_book.ended_outcome",
    "hand_cards.table_id",
    "hand_cards.suit",
    "hand_cards.rank",
    "hand_cards.holder",
    "hand_steps.table_id",
    "hand_steps.kind",
    "hand_steps.position",
    "hand_steps.suit",
    "hand_steps.rank",
    "hand_steps.second_suit",
    "hand_steps.second_rank",
    "hand_steps.game",
    "hand_steps.announcement",
    "hand_steps.word",
    "hand_steps.traceparent",
    "hands.table_id",
    "hands.give_up_asked_by",
    "hands.give_up_declined_by",
    "hands.give_up_claim",
    "hands.give_up_agreed_by",
    "hands.give_up_demanded",
    "hands.shortening_refused_by",
    "hands.played_open",
    "hands.end_traceparent",
    "kontra_no_words.table_id",
    "kontra_no_words.position",
    "kontra_no_words.word",
    "game_list.table_id",
    "game_list.seat_1_kind",
    "game_list.seat_2_kind",
    "game_list.seat_3_kind",
    "game_list.game",
    "game_list.announcement",
    "game_list.kontra_word",
    "game_list.kind",
    "game_list.ending",
    "game_list.demanded",
    "passed_in_hands.table_id",
    "passed_in_hands.seat_1_kind",
    "passed_in_hands.seat_2_kind",
    "passed_in_hands.seat_3_kind",
    "game_cards.table_id",
    "game_cards.pile",
    "game_cards.suit",
    "game_cards.rank",
    "receipts.command_id",
    "receipts.command",
    "receipts.table_id",
    "receipts.refusal",
    "web_push_subscriptions.id",
    "web_push_subscriptions.endpoint",
    "web_push_subscriptions.p256dh",
    "web_push_subscriptions.auth",
    "web_push_subscriptions.language",
    "serving_revisions.revision",
}
# webauth's own table, which its frame exports and erases.
FRAMES_TABLE = "sessions"


def test_every_text_column_of_the_schema_is_read_for_persons_or_names_nobody(engine):
    with engine.connect() as connection:
        stored = {
            f"{row.table_name}.{row.column_name}"
            for row in connection.execute(
                text(
                    "SELECT table_name, column_name FROM information_schema.columns"
                    " WHERE table_schema = current_schema() AND udt_name IN ('text', '_text', 'varchar')"
                    " AND table_name <> :frames"
                ),
                {"frames": FRAMES_TABLE},
            )
        }
    columns = (*ID_COLUMNS, *(name for name, _ in NAMES_BESIDE), *RECEIPT_NAMES, *TABLE_NAMES, SENT_AWAY_PAYLOAD)
    read = {f"{column.table.name}.{column.name}" for column in columns}

    assert stored - read - NAMING_NOBODY == set()
    assert read & NAMING_NOBODY == set()


def test_a_hand_that_ends_during_the_read_is_in_the_running_hand_or_in_the_game_list(postgres_template):
    with scene_of_a_running_hand(postgres_template) as (engine, _):
        statements, _ = statements_of(engine, lambda: export_of(engine, ANNA))
    found = []

    for number in range(1, statements + 1):
        with scene_of_a_running_hand(postgres_template) as (engine, writer):

            def end_after(sent, number=number, writer=writer):
                if sent == number:
                    end_the_running_hand(writer)

            _, held = statements_of(engine, lambda engine=engine: export_of(engine, ANNA), end_after)

        found.append((len(held.data.get("hands", [])), len(held.data.get("games", []))))

    assert set(found) <= {(1, 0), (0, 1)}


def census_of(engine, subject) -> PersonCounts:
    return SkatPersonHoldings(engine).census(subject)


READS = [pytest.param(export_of, id="export"), pytest.param(census_of, id="count")]


@pytest.mark.parametrize("read", READS)
def test_a_read_of_a_person_finishes_while_another_transaction_holds_the_tables_rows(engine, database_url, read):
    seed_people(engine)
    holder = create_store_engine(database_url)
    try:
        with PostgresTableTransactions(holder).begin() as transaction:
            for table_id in (RUNNING, SERIES, LEFT, AGENTS):
                transaction.locked_table(TableId(table_id))
            transaction.locked_book_entries_at(TableId(AGENTS))
            reader = WorkInAThread(lambda: read(engine, ANNA))
            reader.start()
            reader.join(HANG_DEADLINE_SECONDS)

            assert not reader.is_alive()
    finally:
        holder.dispose()
    assert reader.outcome


@pytest.mark.parametrize("read", READS)
def test_an_unreachable_database_raises_the_error_the_routes_answer_503_for(database_url, relay_in_front_of, read):
    relay = relay_in_front_of(database_url)
    relay.refuse()
    engine = create_store_engine(relay.url)

    with pytest.raises(StoreUnavailableError):
        read(engine, ANNA)

    engine.dispose()


def test_an_export_of_a_read_that_holds_a_table_without_a_section_fails_and_names_the_table(engine):
    seed_people(engine)
    with engine.connect() as connection:
        places = find_person(connection, ANNA)

    with pytest.raises(LookupError, match=hand_cards.name):
        export_from(replace(places, rows={**places.rows, hand_cards: []}))


def test_her_agent_alone_at_a_dealt_table_adds_no_hand_to_her_export(engine):
    record = table_in(HandProgress())
    chairs = tuple(
        replace(chair, occupant=Occupant("account-haydn", "Haydn", OccupantKind.AGENT, TAKER))
        if chair.seat == 1
        else chair
        for chair in record.chairs
    )

    held = export_of_the_stored(engine, replace(record, chairs=chairs), TAKER)

    assert [chair["my_agent"] for chair in held.data["chairs"]] == [True]
    assert "hands" not in held.data
    assert [each.kind for each in held.withheld] == ["other_account"]


def export_of_the_stored(engine, record, subject, *, played_at=AT) -> HeldExport:
    with PostgresTableTransactions(engine).begin() as transaction:
        store_record(transaction, record, played_at=played_at)
    return export_of(engine, subject)


def with_progress(record, **changes):
    return replace(record, progress=replace(record.progress, **changes))


def test_a_chair_at_a_table_before_its_first_deal_adds_no_hand(engine):
    held = export_of_the_stored(engine, a_table(), "account-anna", played_at=None)

    assert [chair["seat"] for chair in held.data["chairs"]] == [1]
    assert "hands" not in held.data


MIDDLEHAND, FOREHAND, REARHAND = "account-middlehand", "account-forehand", "account-rearhand"
TAKER = "account-taker"
DEMANDED = with_progress(
    table_in(declared_herz_hand()),
    shortening_refused_by=Position.REARHAND,
    played_open=frozenset({Position.REARHAND}),
    give_up_demanded=Announcement.SCHNEIDER,
    no_words=frozenset({NoWordSaid(Position.REARHAND, Word.KONTRA)}),
)
FIRST_CARD_WORDS = TableOptions(
    kontra=KontraOptions(KontraSayer.ANY_OPPONENT, KontraReach.KONTRA_RE, KontraDeadline.FIRST_CARD)
)


def taken_over(record, leaver, sitter=TAKER):
    """The record once `leaver` stood up in the running hand and `sitter` sat down on that chair."""
    seat = seat_of(record, leaver).seat
    freed = with_occupant(record, seat, None)
    return with_occupant(freed, seat, Occupant(sitter, "Taker", OccupantKind.PERSON))


def test_who_takes_a_chair_in_a_running_hand_gets_nothing_the_earlier_sitter_did(engine):
    declared = HandProgress(
        auction=(Bid(Position.MIDDLEHAND, 18), Pass(Position.FOREHAND), Pass(Position.REARHAND)),
        declaring=(
            TakeSkat(),
            PutBack((DECK[10], DECK[11])),
            Declare(GameKind.HERZ, hand=False, ouvert=False, announcement=Announcement.NONE),
        ),
        plays=(CardPlayed(Position.FOREHAND, DECK[0]), CardPlayed(Position.MIDDLEHAND, DECK[16])),
    )
    record = with_progress(taken_over(table_in(declared), MIDDLEHAND), abort_yes=frozenset({1}))

    held = export_of_the_stored(engine, record, TAKER)

    still_held = cards(12, 13, 14, 15, 17, 18, 19)
    assert held.data["hands"] == [
        {"table": record.id.value, "seat": 1, "answers": ["voted-to-abort"], "cards": still_held}
    ]
    assert held.withheld == (others("other_account", 1), others("hand_seat", 3), others("skat", 1))


def passed_in_after(change_of_sitter=lambda record: record):
    """The table whose third pass ended the hand, `change_of_sitter` applied to its chairs before that pass."""
    record = table_in(HandProgress())
    for position in (Position.MIDDLEHAND, Position.REARHAND):
        record = apply_step(record, Pass(position)).table
    return apply_step(change_of_sitter(record), Pass(Position.FOREHAND)).table


@pytest.mark.parametrize(
    ("record", "subject", "expected"),
    [
        pytest.param(
            asked_to_shorten(Position.FOREHAND),
            MIDDLEHAND,
            {"answers": ["asked-to-shorten"], "claim": "none"},
            id="a shortening she asked for, with its level",
        ),
        pytest.param(
            asked_to_shorten(Position.FOREHAND),
            FOREHAND,
            {"answers": ["agreed-to-shorten"]},
            id="her yes to a shortening",
        ),
        pytest.param(
            asked_by_the_declarer(Position.FOREHAND),
            FOREHAND,
            {"answers": ["declined-give-up"]},
            id="her no to a give-up",
        ),
        pytest.param(
            asked_by_an_opponent(Position.FOREHAND, open_play=True),
            FOREHAND,
            {"answers": ["asked-by-open-play"]},
            id="her open play that waits for the declarer's answer",
        ),
        pytest.param(
            DEMANDED,
            REARHAND,
            {"answers": ["refused-to-shorten", "played-open", "no-kontra"]},
            id="her no to a shortening, her open cards and her no word",
        ),
        pytest.param(DEMANDED, MIDDLEHAND, {"demanded": "schneider"}, id="the level her refusals raised as declarer"),
        pytest.param(
            taken_over(replace(DEMANDED, options=FIRST_CARD_WORDS), REARHAND),
            TAKER,
            {},
            id="nothing of an earlier sitter's no, open cards and no word",
        ),
        pytest.param(
            taken_over(DEMANDED, MIDDLEHAND), TAKER, {}, id="not the level an earlier declarer's refusals raised"
        ),
        pytest.param(
            taken_over(DEMANDED, MIDDLEHAND, sitter=MIDDLEHAND),
            MIDDLEHAND,
            {"demanded": "schneider"},
            id="her own chair she left and took back",
        ),
        pytest.param(
            between_games(series=Series(12, 1, end_proposal=an_end_proposal(1))),
            MIDDLEHAND,
            {"answers": ["proposed-series-end"]},
            id="her proposal to end the series",
        ),
    ],
)
def test_what_her_seat_answered_stands_with_her_hand(engine, record, subject, expected):
    held = export_of_the_stored(engine, record, subject)

    (hand,) = held.data["hands"]
    assert {key: hand[key] for key in ("answers", "claim", "demanded") if key in hand} == expected


SERIES_END_REFUSED = between_games(series=Series(12, 1, end_refused_by=frozenset({1})))


@pytest.mark.parametrize(
    ("record", "subject", "left_out"),
    [
        pytest.param(
            taken_over(passed_in_after(), MIDDLEHAND),
            TAKER,
            3,
            id="a passed-in hand's pass, at a chair taken after the hand",
        ),
        pytest.param(
            passed_in_after(lambda record: taken_over(record, MIDDLEHAND)),
            TAKER,
            3,
            id="a passed-in hand's pass, at a chair taken during the hand",
        ),
        pytest.param(
            passed_in_after(), MIDDLEHAND, 3, id="a passed-in hand's pass, at a chair she passed from herself"
        ),
        pytest.param(
            taken_over(SERIES_END_REFUSED, MIDDLEHAND),
            TAKER,
            1,
            id="a no to ending the series, at a chair an earlier sitter refused from",
        ),
        pytest.param(
            SERIES_END_REFUSED,
            MIDDLEHAND,
            1,
            id="a no to ending the series, at a chair she may have refused from herself",
        ),
    ],
)
def test_what_a_seat_alone_names_is_withheld_and_never_listed_as_the_sitters(engine, record, subject, left_out):
    held = export_of_the_stored(engine, record, subject)

    assert "hands" not in held.data
    assert Withheld("hand_seat", left_out, WithheldReason.OTHERS) in held.withheld


@pytest.mark.parametrize(
    ("entry", "outcome", "skats_left_out"),
    [
        pytest.param(
            replace(a_ramsch_entry(), durchmarsch_seat=1, cards=a_game_cards(laid_skat=DECK[28:30])),
            {"kind": "ramsch", "points": 47, "score": -47, "durchmarsch": True},
            2,
            id="her Durchmarsch in a Ramsch, with the skat as dealt and as laid",
        ),
        pytest.param(
            replace(an_entry(), declarer_seat=2, ending=GameEnding.GIVEN_UP, ended_by_seat=1),
            {"kind": "declared", "ended": "given-up"},
            0,
            id="the game she gave up as a defender",
        ),
    ],
)
def test_a_finished_game_shows_what_it_came_to_for_her_seat(engine, entry, outcome, skats_left_out):
    held = export_of_the_stored(engine, a_listed_game(entry), MIDDLEHAND)

    (game,) = held.data["games"]
    assert {key: game[key] for key in ("kind", "points", "score", "durchmarsch", "ended") if key in game} == outcome
    assert sum(each.count for each in held.withheld if each.kind == "skat") == skats_left_out
