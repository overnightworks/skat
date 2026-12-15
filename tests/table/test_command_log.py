"""What a table command writes to the log: one line under the fleet's name, on the trace it ran in, with the
refusal's own code and never what the person said or did.
"""

import itertools
import random

import pytest
from logline import Outcome, current_traceparent, unit_trace

from skat.table.auction import AuctionAction, AuctionCommand
from skat.table.auction_plans import AUCTION_STEP
from skat.table.command_log import CommandNotRun
from skat.table.records import CreateTable, Refusal, SitDown, StopPlaying, TableId
from skat.table.rules import CREATE_TABLE_COMMAND, SIT_DOWN_COMMAND
from skat.table.series_end import STOP_PLAYING_COMMAND
from skat.table.service import TableService
from tests.support.attendance import streaming
from tests.support.ended_tables import be_at_the_series_end
from tests.support.fake_tables import FakeTableStore, numbered_service
from tests.support.faulty_tables import FaultyTableTransactions
from tests.support.log_lines import lines_of, logged
from tests.support.seated_tables import SEATED

OPENER, VISITOR, THIRD = SEATED
EVENT = "table_command.ended"


@pytest.fixture
def store():
    return FakeTableStore()


@pytest.fixture
def service(store):
    # Seed 7 makes seat 2 the first dealer, so seat 1 opens the auction.
    return numbered_service(store, random.Random(7))  # noqa: S311 - a seeded source makes the deal reproducible in tests


class TestTableCommandLine:
    def test_an_accepted_command_writes_one_ok_line_with_the_command_and_the_table_on_the_running_trace(
        self, service, table_id, capsys
    ):
        with logged(capsys) as lines, unit_trace(None):
            trace_id = current_traceparent().split("-")[1]
            service.sit(VISITOR, SitDown("command-sit", table_id, 2), streaming())

        (line,) = lines_of(lines, EVENT)
        assert (line["command"], line["table_id"], line["outcome"]) == (SIT_DOWN_COMMAND, table_id, Outcome.OK)
        assert (line["duration_ms"] >= 0, line["trace_id"]) == (True, trace_id)

    def test_a_refused_command_writes_one_refused_line_with_the_refusals_own_code(self, service, table_id, capsys):
        with logged(capsys) as lines:
            service.sit(VISITOR, SitDown("command-sit", table_id, 1), streaming())

        (line,) = lines_of(lines, EVENT)
        assert (line["outcome"], line["reason"]) == (Outcome.REFUSED, Refusal.SEAT_TAKEN)

    @pytest.mark.parametrize(
        ("sender", "seat", "on_turn"),
        [(OPENER, 1, True), (VISITOR, 2, False)],
        ids=["a-seat-on-turn", "a-seat-not-on-turn"],
    )
    def test_a_stale_command_writes_the_seat_the_versions_and_whether_the_seat_is_on_turn(
        self, service, store, table_id, capsys, sender, seat, on_turn
    ):
        service.sit(VISITOR, SitDown("command-sit-visitor", table_id, 2), streaming())
        service.sit(THIRD, SitDown("command-sit-third", table_id, 3), streaming())
        stale = AuctionCommand("command-pass", table_id, 1, AuctionAction.PASS, None)

        with logged(capsys) as lines:
            service.run(AUCTION_STEP, sender, stale, streaming())

        (line,) = lines_of(lines, EVENT)
        assert (line["outcome"], line["reason"]) == (Outcome.REFUSED, Refusal.STALE_VERSION)
        assert (line["seat"], line["sent_version"], line["table_version"], line["on_turn"]) == (
            seat,
            1,
            store.tables[table_id].version,
            on_turn,
        )

    def test_a_refused_command_sent_again_under_its_id_writes_the_same_facts(self, service, store, table_id, capsys):
        service.sit(VISITOR, SitDown("command-sit-visitor", table_id, 2), streaming())
        service.sit(THIRD, SitDown("command-sit-third", table_id, 3), streaming())
        stale = AuctionCommand("command-pass", table_id, 1, AuctionAction.PASS, None)
        service.run(AUCTION_STEP, OPENER, stale, streaming())

        with logged(capsys) as lines:
            service.run(AUCTION_STEP, OPENER, stale, streaming())

        (line,) = lines_of(lines, EVENT)
        assert (line["reason"], line["seat"], line["sent_version"]) == (Refusal.STALE_VERSION, 1, 1)
        assert line["table_version"] == store.tables[table_id].version

    def test_a_command_for_no_table_is_refused_and_logs_no_id_the_client_wrote(self, service, capsys):
        with logged(capsys) as lines:
            service.sit(VISITOR, SitDown("command-sit", "not-a-table-id", 1), streaming())

        (line,) = lines_of(lines, EVENT)
        assert (line["outcome"], line["reason"], line["table_id"]) == (Outcome.REFUSED, CommandNotRun.NO_TABLE, None)

    def test_opening_a_table_writes_one_ok_line_with_the_id_of_the_table_it_made(self, service, capsys):
        with logged(capsys) as lines:
            opened = service.create(OPENER, CreateTable(command_id="command-open"))

        (line,) = lines_of(lines, EVENT)
        assert (line["command"], line["table_id"], line["outcome"]) == (CREATE_TABLE_COMMAND, opened.id, Outcome.OK)

    def test_opening_a_table_again_under_the_same_command_id_writes_the_id_of_the_table_it_made_before(
        self, service, capsys
    ):
        opened = service.create(OPENER, CreateTable(command_id="command-open"))

        with logged(capsys) as lines:
            service.create(OPENER, CreateTable(command_id="command-open"))

        (line,) = lines_of(lines, EVENT)
        assert (line["table_id"], line["outcome"]) == (opened.id, Outcome.OK)

    def test_opening_a_table_whose_first_commit_the_first_read_did_not_see_writes_the_id_of_the_table_that_commit_made(
        self, capsys
    ):
        store = FakeTableStore()
        numbers = itertools.count(1)

        def new_table_id() -> TableId:
            return TableId(f"{next(numbers):032x}")

        made = TableService(store, new_table_id=new_table_id).create(OPENER, CreateTable(command_id="command-open"))
        blind = TableService(FaultyTableTransactions(store, blind_first_replay=True), new_table_id=new_table_id)

        with logged(capsys) as lines:
            replayed = blind.create(OPENER, CreateTable(command_id="command-open"))

        (line,) = lines_of(lines, EVENT)
        assert (replayed.id, line["table_id"], line["outcome"]) == (made.id, made.id, Outcome.OK)

    @pytest.mark.parametrize(
        ("stopper", "outcome", "reason"),
        [(OPENER, Outcome.OK, None), (VISITOR, Outcome.REFUSED, Refusal.NOT_SEATED)],
        ids=["by-a-seated-person", "by-a-stranger"],
    )
    def test_stopping_a_table_writes_one_line_with_the_refusal_of_a_stopper_who_may_not(
        self, service, store, table_id, capsys, stopper, outcome, reason
    ):
        be_at_the_series_end(store, table_id)
        with logged(capsys) as lines:
            service.stop_playing(stopper, StopPlaying("command-stop", table_id))

        (line,) = lines_of(lines, EVENT)
        assert (line["command"], line["outcome"], line.get("reason")) == (STOP_PLAYING_COMMAND, outcome, reason)
