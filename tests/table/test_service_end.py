import itertools
from contextlib import nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from skat.engine.bidding import Pass
from skat.engine.cards import Card, Rank, Suit
from skat.engine.deal import Position
from skat.engine.declaration import TakeSkat
from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.auction_plans import AUCTION_STEP
from skat.table.declaring import DECLARING_STEP, DeclaringCommand
from skat.table.playing import PLAY_CARD, PlayCardCommand
from skat.table.ready import MARK_READY, ReadyCommand
from skat.table.records import (
    Actor,
    CreateTable,
    EndedTable,
    Ending,
    EndReason,
    HandProgress,
    Occupant,
    OccupantKind,
    Refusal,
    Series,
    SitDown,
    StandUp,
    StopPlaying,
    TableId,
    TableRecord,
)
from skat.table.rules import CREATE_TABLE_COMMAND, STAND_UP, played_series_of, with_occupant
from skat.table.series_end import END_ANSWER_SECONDS, STOP_PLAYING_COMMAND
from skat.table.service import CommandIdReusedError, TableService
from skat.table.views import EndedView
from tests.support.attendance import streaming
from tests.support.fake_tables import FakeTableStore
from tests.support.faulty_tables import FaultyTableTransactions
from tests.support.played_game import after_the_first_game, an_entry

OPENER = Actor(account_id="account-opener", display_name="Anna")
VISITOR = Actor(account_id="account-visitor", display_name="Ben")
NOBODY = frozenset[str]()
THIRD = Actor(account_id="account-third", display_name="Cleo")
ENDED_AT = datetime(2026, 11, 9, 12, 0, tzinfo=UTC)
EMPTY_SECONDS = 7
UNPLAYED_DAYS = 90


@pytest.fixture
def store():
    return FakeTableStore(clock=lambda: ENDED_AT)


@pytest.fixture
def service(store):
    numbers = itertools.count(1)
    return TableService(store, new_table_id=lambda: TableId(f"{next(numbers):032x}"), now=lambda: ENDED_AT)


@pytest.fixture
def table_id(service, store):
    """An opened table that has waited its time, since nobody was there."""
    opened = TableId(service.create(OPENER, CreateTable(command_id="command-open")).id)
    stamp(store, opened, EMPTY_SECONDS)
    return opened


@pytest.fixture
def table(store, table_id):
    return store.tables[table_id.value]


@pytest.fixture
def dealt_id(service, table_id):
    """The table after a third person sat down and the first hand was dealt."""
    service.sit(VISITOR, SitDown("command-sit-ben", table_id.value, 2), streaming())
    service.sit(THIRD, SitDown("command-sit-cleo", table_id.value, 3), streaming())
    return table_id


def end_empty(service, table_id, connected=NOBODY):
    return service.server_steps().end_empty_table(table_id, nullcontext(streaming(connected)), EMPTY_SECONDS)


class TestEndEmptyTable:
    def test_ends_a_table_nobody_is_connected_to_with_one_version_bump_and_no_new_receipt(
        self, service, store, table_id
    ):
        before = store.tables[table_id.value]
        receipts_before = dict(store.receipts)

        assert end_empty(service, table_id) is True

        assert store.tables[table_id.value] == EndedTable(table_id, before.version + 1, Ending.empty(EMPTY_SECONDS))
        assert store.receipts == receipts_before

    def test_stamps_the_end_with_the_service_clock(self, service, store, table_id):
        end_empty(service, table_id)

        assert store.ended_at[table_id.value] == ENDED_AT

    @pytest.mark.parametrize("connected", [frozenset({"account-opener"}), None], ids=["a-member", "presence-stopped"])
    def test_changes_nothing_unless_nobody_is_connected(self, service, store, table_id, connected):
        written = dict(store.tables)

        assert end_empty(service, table_id, connected) is False
        assert store.tables == written

    def test_keeps_a_table_whose_wait_is_not_up_on_the_stores_clock(self, service, store, table_id):
        stamp(store, table_id, EMPTY_SECONDS - 1)

        assert end_empty(service, table_id) is False
        assert isinstance(store.tables[table_id.value], TableRecord)

    def test_clears_the_time_of_a_table_someone_is_at_and_never_ends_it(self, service, store, table_id):
        assert end_empty(service, table_id, SOMEBODY) is False

        assert store.empty_since_by_table[table_id.value] is None
        assert isinstance(store.tables[table_id.value], TableRecord)

    def test_a_second_run_changes_nothing(self, service, store, table_id):
        end_empty(service, table_id)
        written = dict(store.tables)

        assert end_empty(service, table_id) is False
        assert store.tables == written

    def test_changes_nothing_for_a_table_that_does_not_exist(self, service, store):
        assert end_empty(service, TableId("0" * 32)) is False
        assert store.tables == {}

    def test_deletes_the_receipts_of_the_table_but_its_create_receipt_and_those_of_other_tables(
        self, service, store, table_id
    ):
        service.sit(VISITOR, SitDown("command-sit", table_id.value, 2), streaming())
        other = service.create(VISITOR, CreateTable(command_id="command-other"))
        service.sit(OPENER, SitDown("command-sit-other", other.id, 2), streaming())
        others = {key: receipt for key, receipt in store.receipts.items() if receipt.table_id.value == other.id}

        end_empty(service, table_id)

        left = {key: receipt for key, receipt in store.receipts.items() if receipt.table_id == table_id}
        assert [(receipt.command_id, receipt.command) for receipt in left.values()] == [
            ("command-open", CREATE_TABLE_COMMAND)
        ]
        assert {key: receipt for key, receipt in store.receipts.items() if key in others} == others

    def test_the_ended_table_has_no_chairs_hand_result_or_watchers(self, service, store, table_id):
        service.sit(VISITOR, SitDown("command-sit", table_id.value, 2), streaming())

        end_empty(service, table_id)

        view = service.view(OPENER, table_id.value, streaming())
        assert view.chairs == ()
        assert [view.hand, view.result, view.passed_in] == [None, None, None]
        assert view.watchers == 0
        assert view.ended == EndedView(EndReason.EMPTY, EMPTY_SECONDS, None, None, None, None)

    def test_the_wait_is_stored_with_the_end(self, service, table_id):
        service.server_steps().end_empty_table(table_id, nullcontext(streaming()), 7)

        assert service.view(OPENER, table_id.value, streaming()).ended.empty_seconds == 7


class TestADealtTablePauses:
    def assert_kept(self, service, store, table_id):
        written = (dict(store.tables), dict(store.receipts))

        assert end_empty(service, table_id) is False
        assert store.tables == written[0]
        assert store.receipts == written[1]
        assert isinstance(store.tables[table_id.value], TableRecord)

    def test_a_running_hand_is_kept_with_every_row(self, service, store, dealt_id):
        assert store.tables[dealt_id.value].hand is not None

        self.assert_kept(service, store, dealt_id)

    def test_a_pending_result_and_its_list_are_kept(self, service, store, dealt_id):
        store.tables[dealt_id.value] = after_the_first_game(store.tables[dealt_id.value])

        self.assert_kept(service, store, dealt_id)

    def test_a_passed_in_hand_is_kept(self, service, store, dealt_id):
        passes = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
        store.tables[dealt_id.value] = replace(store.tables[dealt_id.value], hand=None, progress=HandProgress(passes))

        self.assert_kept(service, store, dealt_id)


class TestAtAnEndedTable:
    @pytest.fixture
    def ended_id(self, service, table_id):
        end_empty(service, table_id)
        return table_id

    def test_a_create_retry_returns_the_ended_table_and_makes_no_second_one(self, service, store, ended_id):
        again = service.create(OPENER, CreateTable(command_id="command-open"))

        assert again.id == ended_id.value
        assert again.ended == EndedView(EndReason.EMPTY, EMPTY_SECONDS, None, None, None, None)
        assert list(store.tables) == [ended_id.value]

    @pytest.mark.parametrize(
        "command",
        [
            pytest.param(
                lambda service, table_id: service.sit(VISITOR, SitDown("c-sit", table_id, 2), streaming()), id="sit"
            ),
            pytest.param(
                lambda service, table_id: service.run(STAND_UP, OPENER, StandUp("c-stand", table_id), streaming()),
                id="stand",
            ),
            pytest.param(
                lambda service, table_id: service.run(
                    AUCTION_STEP,
                    OPENER,
                    AuctionCommand("c-auction", table_id, 1, AuctionAction.PASS, None),
                    streaming(),
                ),
                id="auction",
            ),
            pytest.param(
                lambda service, table_id: service.run(
                    DECLARING_STEP, OPENER, DeclaringCommand("c-declaring", table_id, 1, TakeSkat()), streaming()
                ),
                id="declaring",
            ),
            pytest.param(
                lambda service, table_id: service.run(
                    PLAY_CARD, OPENER, PlayCardCommand("c-card", table_id, 1, Card(Suit.KREUZ, Rank.SEVEN)), streaming()
                ),
                id="card",
            ),
            pytest.param(
                lambda service, table_id: service.run(
                    MARK_READY, OPENER, ReadyCommand("c-ready", table_id, 1, 1), streaming()
                ),
                id="ready",
            ),
        ],
    )
    def test_a_command_finds_no_table_and_writes_nothing(self, service, store, ended_id, command):
        written = (dict(store.tables), dict(store.receipts))

        assert command(service, ended_id.value) is None
        assert store.tables == written[0]
        assert store.receipts == written[1]

    def test_the_server_frees_no_chair_and_deals_nothing(self, service, store, ended_id):
        written = dict(store.tables)

        assert service.server_steps().free_held_chair(ended_id, OPENER.account_id, nullcontext(True)) is False
        assert (
            service.server_steps().deal_next(ended_id, nullcontext(streaming(frozenset({OPENER.account_id})))) is False
        )
        assert store.tables == written

    def test_the_create_command_id_is_refused_for_another_request(self, service, ended_id):
        other = service.create(VISITOR, CreateTable(command_id="command-other"))

        sit_down = SitDown("command-open", other.id, 2)

        with pytest.raises(CommandIdReusedError):
            service.sit(OPENER, sit_down, streaming())

    def test_lists_no_empty_wait_for_it(self, service, ended_id):
        assert service.server_steps().due_empty_tables(EMPTY_SECONDS) == ()


def test_a_deal_asked_for_with_presence_stopped_deals_nothing(service, store, dealt_id):
    table_id = dealt_id
    passes = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
    store.tables[table_id.value] = replace(store.tables[table_id.value], hand=None, progress=HandProgress(passes))
    written = dict(store.tables)

    assert service.server_steps().deal_next(table_id, nullcontext(None)) is False
    assert store.tables == written


SOMEBODY = frozenset({"account-opener"})


def stamp(store, table_id, seconds_ago):
    store.empty_since_by_table[table_id.value] = ENDED_AT - timedelta(seconds=seconds_ago)


def note(service, table_id, connected):
    return service.server_steps().note_presence(table_id, nullcontext(streaming(connected)), EMPTY_SECONDS)


class TestNotePresence:
    def test_a_created_table_is_stamped_with_the_stores_clock(self, service, store):
        opened = service.create(VISITOR, CreateTable(command_id="command-other"))

        assert store.empty_since_by_table[opened.id] == ENDED_AT

    def test_the_sit_that_deals_the_first_hand_clears_the_time_with_no_stream_open(self, store, dealt_id):
        assert store.empty_since_by_table[dealt_id.value] is None

    def test_a_view_and_a_sit_that_deals_nothing_leave_the_time_as_it_is(self, service, store, table_id):
        stamp(store, table_id, 3)

        service.view(OPENER, table_id.value, streaming())
        service.sit(VISITOR, SitDown("command-sit-ben", table_id.value, 2), streaming())

        assert store.empty_since_by_table[table_id.value] == ENDED_AT - timedelta(seconds=3)

    def test_the_last_leave_stamps_a_table_with_no_time_and_changes_nothing_else(self, service, store, table_id):
        store.empty_since_by_table[table_id.value] = None
        before = store.tables[table_id.value]

        assert note(service, table_id, NOBODY) is False

        assert store.empty_since_by_table[table_id.value] == ENDED_AT
        assert store.tables[table_id.value] == before

    def test_a_leave_keeps_an_earlier_time(self, service, store, table_id):
        stamp(store, table_id, 3)

        note(service, table_id, NOBODY)

        assert store.empty_since_by_table[table_id.value] == ENDED_AT - timedelta(seconds=3)

    def test_an_arrival_before_the_time_is_up_clears_the_time(self, service, store, table_id):
        stamp(store, table_id, EMPTY_SECONDS - 1)

        assert note(service, table_id, SOMEBODY) is False

        assert store.empty_since_by_table[table_id.value] is None
        assert isinstance(store.tables[table_id.value], TableRecord)

    def test_an_arrival_after_the_time_is_up_ends_the_table(self, service, store, table_id):
        stamp(store, table_id, EMPTY_SECONDS)

        assert note(service, table_id, SOMEBODY) is True

        assert isinstance(store.tables[table_id.value], EndedTable)

    @pytest.mark.parametrize("connected", [None, SOMEBODY], ids=["presence-stopped", "someone-without-a-time"])
    def test_changes_nothing_when_the_presence_cannot_tell_or_there_is_no_time_to_clear(
        self, service, store, table_id, connected
    ):
        store.empty_since_by_table[table_id.value] = None
        written = dict(store.empty_since_by_table), dict(store.tables)

        assert note(service, table_id, connected) is False
        assert dict(store.empty_since_by_table) == written[0]
        assert dict(store.tables) == written[1]

    def test_changes_nothing_for_a_table_that_does_not_exist(self, service, store):
        assert note(service, TableId("0" * 32), NOBODY) is False
        assert store.tables == {}


class TestDueEmptyTables:
    def test_lists_the_undealt_tables_whose_wait_is_up_the_longest_waiting_first(self, service, store, table_id):
        newer = TableId(service.create(VISITOR, CreateTable(command_id="command-newer")).id)
        stamp(store, newer, EMPTY_SECONDS)
        stamp(store, table_id, EMPTY_SECONDS + 1)

        assert service.server_steps().due_empty_tables(EMPTY_SECONDS) == (table_id, newer)

    @pytest.mark.parametrize("seconds_ago", [None, EMPTY_SECONDS - 1], ids=["without-a-time", "wait-running"])
    def test_lists_no_table_whose_wait_has_not_begun_or_is_not_up(self, service, store, table_id, seconds_ago):
        store.empty_since_by_table[table_id.value] = None
        if seconds_ago is not None:
            stamp(store, table_id, seconds_ago)

        assert service.server_steps().due_empty_tables(EMPTY_SECONDS) == ()

    def test_lists_no_dealt_table(self, service, store, dealt_id):
        stamp(store, dealt_id, EMPTY_SECONDS + 1)

        assert service.server_steps().due_empty_tables(EMPTY_SECONDS) == ()


def last_played(store, table_id, *, days_ago=UNPLAYED_DAYS, seconds_more=0):
    store.last_played_at[table_id.value] = ENDED_AT - timedelta(days=days_ago, seconds=seconds_more)


class TestEndUnplayedTable:
    def test_ends_a_dealt_table_with_a_running_hand_with_one_version_bump_and_the_days_in_force(
        self, service, store, dealt_id
    ):
        before = store.tables[dealt_id.value]
        last_played(store, dealt_id, seconds_more=1)

        assert service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS, nullcontext(streaming())) is True

        assert before.hand is not None
        assert store.tables[dealt_id.value] == EndedTable(dealt_id, before.version + 1, Ending.unplayed(UNPLAYED_DAYS))
        assert store.ended_at[dealt_id.value] == ENDED_AT
        assert dealt_id.value not in store.last_played_at
        assert dealt_id.value not in store.opener_names

    @pytest.mark.parametrize(
        ("seconds_more", "ends"),
        [pytest.param(-1, False, id="a-second-before"), pytest.param(0, True, id="exactly-at-the-end")],
    )
    def test_ends_exactly_when_the_paused_list_says_it_ends(self, service, store, dealt_id, seconds_more, ends):
        last_played(store, dealt_id, seconds_more=seconds_more)

        assert service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS, nullcontext(streaming())) is ends

    def test_a_longer_setting_ends_nothing_that_the_shorter_one_would(self, service, store, dealt_id):
        last_played(store, dealt_id)

        assert service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS + 1, nullcontext(streaming())) is False
        assert isinstance(store.tables[dealt_id.value], TableRecord)

    def test_deletes_the_receipts_but_the_create_receipt(self, service, store, dealt_id):
        last_played(store, dealt_id)

        service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS, nullcontext(streaming()))

        assert [receipt.command for receipt in store.receipts.values()] == [CREATE_TABLE_COMMAND]

    def test_the_ended_table_says_why_with_the_days(self, service, store, dealt_id):
        last_played(store, dealt_id)

        service.server_steps().end_unplayed_table(dealt_id, 90, nullcontext(streaming()))

        assert service.view(OPENER, dealt_id.value, streaming()).ended == EndedView(
            EndReason.UNPLAYED, None, 90, None, None, None
        )

    def test_a_second_run_changes_nothing(self, service, store, dealt_id):
        last_played(store, dealt_id)
        service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS, nullcontext(streaming()))
        written = dict(store.tables)

        assert service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS, nullcontext(streaming())) is False
        assert store.tables == written

    def test_a_table_that_was_played_since_it_was_read_as_due_changes_nothing(self, service, store, dealt_id):
        last_played(store, dealt_id, days_ago=1)
        written = dict(store.tables)

        assert service.server_steps().end_unplayed_table(dealt_id, UNPLAYED_DAYS, nullcontext(streaming())) is False
        assert store.tables == written

    def test_a_table_with_no_hand_dealt_changes_nothing(self, service, store, table_id):
        written = dict(store.tables)

        assert service.server_steps().end_unplayed_table(table_id, UNPLAYED_DAYS, nullcontext(streaming())) is False
        assert store.tables == written

    def test_a_table_ended_empty_changes_nothing(self, service, store, table_id):
        end_empty(service, table_id)
        written = dict(store.tables)

        assert service.server_steps().end_unplayed_table(table_id, UNPLAYED_DAYS, nullcontext(streaming())) is False
        assert store.tables == written


class TestUnplayedTables:
    def test_lists_the_dealt_tables_played_the_days_ago_or_earlier_in_id_order(self, service, store, dealt_id):
        service.create(VISITOR, CreateTable(command_id="command-undealt"))
        recent = TableId(service.create(VISITOR, CreateTable(command_id="command-recent")).id)
        service.sit(OPENER, SitDown("command-sit-recent-1", recent.value, 2), streaming())
        service.sit(THIRD, SitDown("command-sit-recent-2", recent.value, 3), streaming())
        last_played(store, dealt_id)
        last_played(store, recent, days_ago=UNPLAYED_DAYS - 1)

        assert service.server_steps().unplayed_tables(UNPLAYED_DAYS) == (dealt_id,)


def at_the_series_end(store, table_id):
    """The dealt table after its series' last game: no hand, a game on the list and no game left to deal."""
    record = store.tables[table_id.value]
    store.tables[table_id.value] = replace(
        record, hand=None, progress=HandProgress(), game_list=(an_entry(),), series=Series(12, 12)
    )
    return table_id


def stop(service, actor, table_id, command_id="command-stop"):
    return service.stop_playing(actor, StopPlaying(command_id, table_id.value))


class TestStopPlaying:
    @pytest.fixture
    def over_id(self, store, dealt_id):
        return at_the_series_end(store, dealt_id)

    def test_any_seated_person_ends_the_table_with_one_version_bump_and_no_name_kept(self, service, store, over_id):
        before = store.tables[over_id.value]

        result = stop(service, VISITOR, over_id)

        assert result.refusal is None
        assert store.tables[over_id.value] == EndedTable(
            over_id, before.version + 1, Ending.stopped(), played_series_of(before)
        )
        assert store.ended_at[over_id.value] == ENDED_AT
        assert result.view.ended.reason is EndReason.CLOSED
        assert result.view.ended.closed_by_name is None

    def test_keeps_the_create_receipt_and_the_stop_receipt_and_deletes_the_others(self, service, store, over_id):
        stop(service, OPENER, over_id)

        assert sorted(receipt.command for receipt in store.receipts.values()) == sorted(
            [STOP_PLAYING_COMMAND, CREATE_TABLE_COMMAND]
        )

    def test_a_retry_with_the_same_command_id_answers_the_ended_view_and_changes_nothing(self, service, store, over_id):
        stop(service, OPENER, over_id)
        written = (dict(store.tables), dict(store.receipts))

        again = stop(service, OPENER, over_id)

        assert again.view.ended.reason is EndReason.CLOSED
        assert written == (store.tables, store.receipts)

    def test_a_second_person_after_the_end_finds_no_live_table(self, service, store, over_id):
        stop(service, OPENER, over_id)
        written = (dict(store.tables), dict(store.receipts))

        assert stop(service, VISITOR, over_id, "command-stop-ben") is None
        assert written == (store.tables, store.receipts)

    def test_the_command_id_is_refused_for_another_table(self, service, store, over_id):
        other = at_the_series_end(store, TableId(service.create(OPENER, CreateTable(command_id="command-other")).id))
        stop(service, OPENER, over_id)

        with pytest.raises(CommandIdReusedError):
            stop(service, OPENER, other)

    def test_the_command_id_is_refused_for_another_table_when_a_rival_stop_commits_between_lookup_and_receipt(
        self, store, service, over_id
    ):
        other = at_the_series_end(store, TableId(service.create(OPENER, CreateTable(command_id="command-other")).id))
        stop(service, OPENER, over_id)
        blind = TableService(FaultyTableTransactions(store, blind_first_replay=True), now=lambda: ENDED_AT)

        with pytest.raises(CommandIdReusedError):
            stop(blind, OPENER, other)

        assert isinstance(store.tables[other.value], TableRecord)

    @pytest.mark.parametrize(
        ("actor", "refusal"),
        [(Actor("account-stranger", "Dora"), Refusal.NOT_SEATED)],
        ids=["a-watcher-who-sits-nowhere"],
    )
    def test_a_refusal_changes_nothing_and_leaves_the_command_id_free(self, service, store, over_id, actor, refusal):
        written = (dict(store.tables), dict(store.receipts))

        assert stop(service, actor, over_id).refusal is refusal
        assert written == (store.tables, store.receipts)

    def test_a_table_whose_series_is_not_over_is_refused(self, service, store, dealt_id):
        store.tables[dealt_id.value] = replace(store.tables[dealt_id.value], series=Series(12, 2))

        result = stop(service, OPENER, dealt_id)

        assert result.refusal is Refusal.SERIES_NOT_OVER
        assert isinstance(store.tables[dealt_id.value], TableRecord)

    def test_finds_no_table_for_an_unknown_or_an_ended_one(self, service, store, table_id):
        end_empty(service, table_id)
        written = (dict(store.tables), dict(store.receipts))

        assert stop(service, OPENER, table_id) is None
        assert stop(service, OPENER, TableId("0" * 32)) is None
        assert service.stop_playing(OPENER, StopPlaying("command-stop", "not-an-id")) is None
        assert written == (store.tables, store.receipts)

    def test_the_stopped_table_leaves_every_holders_paused_list(self, service, over_id):
        holders = (OPENER, VISITOR, THIRD)

        stop(service, OPENER, over_id)

        assert [service.paused_tables(holder, UNPLAYED_DAYS) for holder in holders] == [(), (), ()]

    def test_tells_the_agents_of_the_table_once_after_the_commit(self, store, table_id):
        told = []
        service = TableService(store, now=lambda: ENDED_AT).with_standing_signal(told.append)
        agent = Actor("account-agent", "Nova", OccupantKind.AGENT, OPENER.account_id)
        service.sit(agent, SitDown("command-agent-sit", table_id.value, 2), streaming())
        store.tables[table_id.value] = replace(
            store.tables[table_id.value], series=Series(12, 12), game_list=(an_entry(),)
        )
        told.clear()

        stop(service, OPENER, table_id)
        stop(service, OPENER, table_id)

        assert told == [frozenset({agent.account_id})]


class TestTheLapseOfTheSeriesEndMinute:
    """A table whose first „Neue Serie“ asked at `ENDED_AT` and whose minute ran out ends in the lapse's transaction."""

    @pytest.fixture
    def asked(self, store, dealt_id):
        record = store.tables[dealt_id.value]
        chairs = (replace(record.chairs[0], ready=True), *record.chairs[1:])
        store.tables[dealt_id.value] = replace(
            record,
            hand=None,
            progress=HandProgress(),
            game_list=(an_entry(),),
            chairs=chairs,
            series=Series(12, 12, new_series_asked_at=ENDED_AT),
        )
        return dealt_id

    def lapse(self, store, table_id, seconds):
        later = ENDED_AT + timedelta(seconds=seconds)
        return TableService(store, now=lambda: later).server_steps().lapse_end_answers(table_id)

    def test_a_seat_silent_for_the_minute_ends_the_table_as_a_close_that_names_nobody(self, store, asked):
        lapse = self.lapse(store, asked, END_ANSWER_SECONDS)

        assert lapse.table_stopped
        assert store.tables[asked.value].ending == Ending.stopped()
        assert store.ended_at[asked.value] == ENDED_AT + timedelta(seconds=END_ANSWER_SECONDS)

    def test_a_minute_with_time_left_changes_nothing_and_says_how_long_is_left(self, store, asked):
        written = dict(store.tables)

        lapse = self.lapse(store, asked, END_ANSWER_SECONDS - 10)

        assert (lapse.table_stopped, 0 < lapse.seconds_left <= 10, store.tables) == (False, True, written)

    def test_a_second_lapse_after_the_end_changes_nothing(self, store, asked):
        self.lapse(store, asked, END_ANSWER_SECONDS)
        written = dict(store.tables)

        again = self.lapse(store, asked, END_ANSWER_SECONDS + 1)

        assert (again.table_stopped, again.seconds_left, store.tables) == (False, None, written)

    def test_every_silent_seat_standing_up_meanwhile_leaves_no_minute_to_lapse(self, store, asked):
        record = store.tables[asked.value]
        store.tables[asked.value] = with_occupant(with_occupant(record, 2, None), 3, None)

        lapse = self.lapse(store, asked, END_ANSWER_SECONDS)

        assert (lapse.table_stopped, lapse.seconds_left) == (False, None)
        assert store.tables[asked.value].series.new_series_asked_at is None

    def test_tells_the_agents_of_the_table_after_the_commit(self, store, asked):
        told = []
        later = ENDED_AT + timedelta(seconds=END_ANSWER_SECONDS)
        service = TableService(store, now=lambda: later).with_standing_signal(told.append)
        record = store.tables[asked.value]
        agent = Occupant("account-agent", "Nova", OccupantKind.AGENT, OPENER.account_id)
        chairs = (*record.chairs[:2], replace(record.chairs[2], occupant=agent))
        store.tables[asked.value] = replace(record, chairs=chairs)

        service.server_steps().lapse_end_answers(asked)

        assert told == [frozenset({agent.account_id})]
