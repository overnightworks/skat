from dataclasses import replace
from functools import partial

import pytest

from skat.engine.bidding import Pass
from skat.engine.deal import Position, next_dealer, positions_from
from skat.table.records import Actor, CreateTable, HandProgress, SitDown, TableId
from skat.table.rules import NEXT_DEAL_PAUSE_SECONDS
from skat.table.service import TableService
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.presence import PAUSE_SWEEP_EVERY_SECONDS
from skat.web.presence_line import PresenceTimer
from skat.web.streams import IDLE_HEARTBEAT
from skat.web.tables import RANK_TOKENS, SUIT_TOKENS, TABLES_PATH
from tests.support.attendance import streaming
from tests.support.fake_tables import FakeTableStore
from tests.support.log_lines import logged
from tests.support.payload_cards import DEALER_SEAT, cards_in, seated_three, wire_cards
from tests.support.played_game import before_the_last_card
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.web.support.presence import (
    FAILURE_NAMING_AN_ACCOUNT,
    OTHER_TABLE,
    TABLE,
    THIRD_PASS_COMMAND,
    OvertakenStore,
    connect,
    end_the_first_game,
    failed_timers,
    occupied_seats,
    pass_hand_in,
    post_pass,
    run,
    view_of_version,
)
from tests.web.support.series import agree_to_end, refuse_to_end
from tests.web.support.skat import Skat, advance, streams_of
from tests.web.support.streams import (
    OPENER,
    SHORT_HEARTBEAT_SECONDS,
    VISITOR,
    next_item,
    next_view,
    run_on_a_loop_of_its_own,
    stream_of,
)

CLEO = Actor(account_id="cleo", display_name="Cleo")


class TestPauseSweep:
    def test_asks_for_the_deal_of_a_table_whose_pause_is_over_with_who_is_connected_then(self, holding, time, deals):
        holding.start_sweeps()
        connect(holding, TABLE, "anna", lambda: None)
        deals.due_now = [TABLE]

        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))

        assert deals.calls == [(TABLE, frozenset({"anna"}))]

    def test_sweeps_every_pause_second_and_not_a_pause_that_is_not_over(self, holding, time, deals):
        holding.start_sweeps()
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS * 3))
        assert deals.calls == []

        deals.due_now = [TABLE, OTHER_TABLE]
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))

        assert [call[0] for call in deals.calls] == [TABLE, OTHER_TABLE]

    def test_who_is_connected_is_read_once_the_deal_holds_the_row(self, holding, time, deals):
        async def anna_returns_while_the_deal_waits():
            await holding.subscribe(TABLE, "anna", lambda: None)

        deals.meanwhile = anna_returns_while_the_deal_waits
        deals.due_now = [TABLE]
        holding.start_sweeps()

        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))

        assert deals.calls == [(TABLE, frozenset({"anna"}))]

    def test_a_deal_wakes_the_table_and_a_refused_deal_wakes_nobody(self, holding, time, deals, wakes):
        connect(holding, TABLE, "anna", wakes.callback("anna"))
        before = wakes.counts["anna"]
        holding.start_sweeps()

        deals.due_now = [TABLE]
        deals.dealt = False
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))
        assert wakes.counts["anna"] == before

        deals.due_now = [TABLE]
        deals.dealt = True
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))
        assert wakes.counts["anna"] == before + 1

    def test_a_failed_deal_writes_the_streak_warning_wakes_nobody_and_the_next_sweep_asks_again(
        self, holding, time, deals, wakes, capsys
    ):
        connect(holding, TABLE, "anna", wakes.callback("anna"))
        before = wakes.counts["anna"]
        deals.failures = [ConnectionError(FAILURE_NAMING_AN_ACCOUNT)]
        deals.due_now = [TABLE]
        holding.start_sweeps()

        with logged(capsys) as lines:
            run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))

        assert wakes.counts["anna"] == before
        assert failed_timers(lines) == [(PresenceTimer.NEXT_DEAL, "warning")]
        assert "anna" not in str(lines)
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))
        assert wakes.counts["anna"] == before + 1

    def test_a_failed_read_of_the_due_pauses_writes_the_sweeps_streak_warning_and_the_next_sweep_reads_again(
        self, holding, time, deals, capsys
    ):
        deals.due_failures = [ConnectionError(FAILURE_NAMING_AN_ACCOUNT)]
        deals.due_now = [TABLE]
        holding.start_sweeps()

        with logged(capsys) as lines:
            run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))

        assert (failed_timers(lines), deals.calls) == ([(PresenceTimer.PAUSE_SWEEP, "warning")], [])
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS))
        assert [call[0] for call in deals.calls] == [TABLE]

    def test_the_server_stopping_ends_the_sweeps_and_a_later_request_stores_no_pause(self, holding, time, deals):
        holding.start_sweeps()
        deals.due_now = [TABLE]

        holding.stop()
        run(holding.deal_soon(OTHER_TABLE))
        run(time.advance(PAUSE_SWEEP_EVERY_SECONDS * 2))

        assert (time.pending, deals.calls, deals.paused) == (0, [], [])


class TestStoringThePause:
    def test_asking_to_deal_soon_stores_the_pause_of_that_table(self, holding, deals):
        run(holding.deal_soon(TABLE))
        run(holding.deal_soon(OTHER_TABLE))

        assert deals.paused == [TABLE, OTHER_TABLE]

    def test_a_pause_that_cannot_be_stored_writes_the_streak_warning_and_asks_nothing_more(
        self, holding, deals, capsys
    ):
        deals.write_failures = [ConnectionError(FAILURE_NAMING_AN_ACCOUNT)]

        with logged(capsys) as lines:
            run(holding.deal_soon(TABLE))

        assert failed_timers(lines) == [(PresenceTimer.NEXT_DEAL_WRITE, "warning")]
        assert "anna" not in str(lines)
        run(holding.deal_soon(TABLE))
        assert deals.paused == [TABLE]


class TestDealNow:
    def test_asks_for_the_deal_at_once_with_who_is_connected_and_starts_no_timer(self, holding, time, deals):
        connect(holding, TABLE, "anna", lambda: None)

        run(holding.deal_now(TABLE))

        assert (deals.calls, time.pending) == ([(TABLE, frozenset({"anna"}))], 0)

    def test_a_deal_wakes_the_table_and_a_refused_deal_wakes_nobody(self, holding, deals, wakes):
        connect(holding, TABLE, "anna", wakes.callback("anna"))
        before = wakes.counts["anna"]

        deals.dealt = False
        run(holding.deal_now(TABLE))
        assert wakes.counts["anna"] == before

        deals.dealt = True
        run(holding.deal_now(TABLE))
        assert wakes.counts["anna"] == before + 1

    def test_a_failed_deal_writes_the_streak_warning_wakes_nobody_and_stores_the_deal_as_due_now(
        self, holding, time, deals, wakes, capsys
    ):
        connect(holding, TABLE, "anna", wakes.callback("anna"))
        before = wakes.counts["anna"]
        deals.failures = [ConnectionError(FAILURE_NAMING_AN_ACCOUNT)]

        with logged(capsys) as lines:
            run(holding.deal_now(TABLE))

        assert wakes.counts["anna"] == before
        assert failed_timers(lines) == [(PresenceTimer.NEXT_DEAL, "warning")]
        assert "anna" not in str(lines)
        assert (deals.deferred, time.pending) == ([TABLE], 0)

    def test_a_deal_that_cannot_be_stored_as_due_now_writes_a_second_streak_warning(self, holding, deals, capsys):
        deals.failures = [ConnectionError(FAILURE_NAMING_AN_ACCOUNT)]
        deals.write_failures = [ConnectionError(FAILURE_NAMING_AN_ACCOUNT)]

        with logged(capsys) as lines:
            run(holding.deal_now(TABLE))

        assert failed_timers(lines) == [
            (PresenceTimer.NEXT_DEAL, "warning"),
            (PresenceTimer.NEXT_DEAL_WRITE, "warning"),
        ]
        assert deals.deferred == []

    def test_once_the_server_stopped_it_asks_with_none_connected_to_say_so(self, holding, deals):
        connect(holding, TABLE, "anna", lambda: None)
        holding.stop()

        run(holding.deal_now(TABLE))

        assert deals.calls == [(TABLE, None)]


class TestNextHandComes:
    def test_the_next_dealer_deals_when_the_pause_ends_and_not_a_moment_before(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]) as streams:
            pass_hand_in(server, table_id, people)
            passed_in = server.store.tables[table_id]

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS - 0.001)
            assert server.store.tables[table_id] == passed_in

            advance(server, time, 0.001)
            record = server.store.tables[table_id]
            assert record.dealer == next_dealer(DEALER_SEAT)
            assert [len(cards) for cards in record.hand.hands.values()] == [10, 10, 10]
            assert record.progress == HandProgress()
            assert record.version == passed_in.version + 1
            for messages in streams:
                view = view_of_version(messages, record.version)
                assert view["passed_in"] is None
                position = next(chair["hand"]["position"] for chair in view["chairs"] if chair["is_mine"])
                assert cards_in(view) == wire_cards(getattr(record.hand, position))

    def test_a_stream_opening_during_the_pause_neither_cuts_it_short_nor_stretches_it(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            pass_hand_in(server, table_id, people)
            passed_in = server.store.tables[table_id]
            pending = time.pending
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 2)

            with streams_of(server, table_id, people[3:]):
                assert time.pending == pending
                advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 2 - 0.001)
                assert server.store.tables[table_id] == passed_in

                advance(server, time, 0.001)
                assert server.store.tables[table_id].version == passed_in.version + 1

                advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)
                assert server.store.tables[table_id].version == passed_in.version + 1

    def test_a_no_to_an_end_proposal_during_the_pause_neither_cuts_it_short_nor_stretches_it(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            pass_hand_in(server, table_id, people)
            assert agree_to_end(server, people[0][0], table_id, "agree-0001").status_code == 200
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 2)

            assert refuse_to_end(server, people[1][0], table_id, "refuse-0001").status_code == 200
            refused = server.store.tables[table_id]
            assert refused.hand is None

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 2 - 0.001)
            assert server.store.tables[table_id] == refused

            advance(server, time, 0.001)
            assert server.store.tables[table_id].version == refused.version + 1

    def test_a_member_away_when_the_pause_ends_keeps_the_table_waiting_and_the_chair(self, server, hold, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[2:3]):
            pass
        with streams_of(server, table_id, people[:2]):
            pass_hand_in(server, table_id, people)
            passed_in = server.store.tables[table_id]

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS)
            assert server.store.tables[table_id] == passed_in

            advance(server, time, hold.settings.chair_hold_seconds - NEXT_DEAL_PAUSE_SECONDS - 1)
            assert occupied_seats(server, table_id) == {1, 2, 3}
            assert server.store.tables[table_id] == passed_in

    def test_a_returning_member_gets_a_fresh_pause_and_then_the_deal_and_keeps_the_chair(self, server, hold, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:2]):
            pass_hand_in(server, table_id, people)
            passed_in = server.store.tables[table_id]
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS + 10)

            with streams_of(server, table_id, people[2:3]):
                advance(server, time, NEXT_DEAL_PAUSE_SECONDS - 0.001)
                assert server.store.tables[table_id] == passed_in

                advance(server, time, 0.001)
                assert server.store.tables[table_id].version == passed_in.version + 1

                advance(server, time, hold.settings.chair_hold_seconds)
                assert occupied_seats(server, table_id) == {1, 2, 3}

    def test_the_hold_of_an_away_member_frees_no_chair_after_a_passed_in_hand_and_the_table_deals_nothing(
        self, server, hold, time
    ):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[2:3]):
            pass
        with streams_of(server, table_id, people[:2]):
            pass_hand_in(server, table_id, people)
            passed_in = server.store.tables[table_id]

            advance(server, time, hold.settings.chair_hold_seconds * 2)

            assert server.store.tables[table_id] == passed_in

    def test_standing_up_during_the_pause_is_allowed_and_the_pause_then_deals_nothing(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            pass_hand_in(server, table_id, people)

            standing = server.stand(people[0][0], table_id)
            server.client.cookies.clear()
            assert standing.status_code == 200, standing.text
            after_standing = server.store.tables[table_id]

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS)

            assert server.store.tables[table_id] == after_standing
            assert after_standing.hand is None

    def test_a_later_hands_end_restarts_the_pause_and_the_earlier_hands_timer_does_nothing(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            pass_hand_in(server, table_id, people)
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 4)

            server.stand(people[0][0], table_id)
            server.client.cookies.clear()
            server.sit(people[0][0], table_id, 1, command_id="command-sit-again")
            server.client.cookies.clear()
            assert server.store.tables[table_id].hand is not None
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 2)

            next_dealers_turn_order = (2, 3, 1)
            pass_hand_in(server, table_id, people, seats_in_turn=next_dealers_turn_order)
            later_hand_passed_in = server.store.tables[table_id]
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS / 4)
            assert server.store.tables[table_id] == later_hand_passed_in

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 3 / 4 - 0.001)
            assert server.store.tables[table_id] == later_hand_passed_in

            advance(server, time, 0.001)
            assert server.store.tables[table_id].version == later_hand_passed_in.version + 1

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)
            assert server.store.tables[table_id].version == later_hand_passed_in.version + 1

    def test_a_retry_of_the_third_pass_during_the_pause_and_after_the_deal_starts_no_timer_and_no_deal(
        self, server, time
    ):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            version = server.store.tables[table_id].version
            post_pass(server, table_id, people[0][0], command_id="pass-seat-1", version=version)
            post_pass(server, table_id, people[1][0], command_id="pass-seat-2", version=version + 1)
            first = post_pass(server, table_id, people[2][0], command_id=THIRD_PASS_COMMAND, version=version + 2)
            pending = time.pending

            during = post_pass(server, table_id, people[2][0], command_id=THIRD_PASS_COMMAND, version=version + 2)
            assert (first.status_code, during.status_code, time.pending) == (200, 200, pending)

            advance(server, time, NEXT_DEAL_PAUSE_SECONDS)
            dealt = server.store.tables[table_id]
            assert dealt.hand is not None

            pending_after_deal = time.pending
            after = post_pass(server, table_id, people[2][0], command_id=THIRD_PASS_COMMAND, version=version + 2)
            assert after.status_code == 200
            assert after.json()["hand"] is not None
            assert after.json()["passed_in"] is None
            assert time.pending == pending_after_deal
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)

            assert during.json() == first.json()
            assert server.store.tables[table_id] == dealt

    @pytest.mark.parametrize("seated", [True, False], ids=["a-hand-runs", "never-dealt"])
    def test_a_stream_opening_when_no_hand_was_passed_in_changes_nothing(self, server, time, seated):
        if seated:
            table_id, people = seated_three(server)
        else:
            people = [server.member()]
            table_id = server.create(people[0][0]).json()["id"]
        server.client.cookies.clear()
        before = server.store.tables[table_id]
        waiting = time.pending

        with streams_of(server, table_id, people[:1]):
            assert time.pending == waiting
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)

            assert server.store.tables[table_id] == before

    def test_a_store_failure_in_the_deal_writes_the_streak_warning_changes_nothing_and_the_next_sweep_deals(
        self, hold, time, capsys
    ):
        store = OvertakenStore()
        server = Skat(lambda: hold, store=store, chair_clock=time.clock, chair_scheduler=time)

        def store_goes_down():
            raise ConnectionError(FAILURE_NAMING_AN_ACCOUNT)

        with server.client:
            table_id, people = seated_three(server)
            server.client.cookies.clear()
            with streams_of(server, table_id, people[:3]):
                pass_hand_in(server, table_id, people)
                passed_in = store.tables[table_id]
                store.meanwhile = store_goes_down

                with logged(capsys) as lines:
                    advance(server, time, NEXT_DEAL_PAUSE_SECONDS)

                assert store.tables[table_id] == passed_in
                assert failed_timers(lines) == [(PresenceTimer.NEXT_DEAL, "warning")]
                assert "anna" not in str(lines)

                advance(server, time, PAUSE_SWEEP_EVERY_SECONDS)

                assert store.tables[table_id].version == passed_in.version + 1

    def test_the_server_stopping_during_the_pause_deals_nothing(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            pass_hand_in(server, table_id, people)
            passed_in = server.store.tables[table_id]

            server.client.portal.call(server.app.state.stop_streams)
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)

            assert (time.pending, server.store.tables[table_id]) == (0, passed_in)

    def test_the_server_stopping_while_the_deal_waits_for_the_row_writes_no_deal(self, hold, time):
        store = OvertakenStore()
        server = Skat(lambda: hold, store=store, chair_clock=time.clock, chair_scheduler=time)

        with server.client:
            table_id, people = seated_three(server)
            server.client.cookies.clear()
            with streams_of(server, table_id, people[:3]):
                pass_hand_in(server, table_id, people)
                passed_in = store.tables[table_id]
                store.meanwhile = lambda: server.client.portal.call(server.app.state.stop_streams)

                advance(server, time, NEXT_DEAL_PAUSE_SECONDS)

                assert store.tables[table_id] == passed_in


def twenty_nine_cards_played(server, table_id, people):
    """Seat 1, the middlehand, plays a Herz Hand game at 18 to its end; each card is the first in deck order the
    engine accepts. The first twenty-nine are stored directly; the returned call plays the thirtieth through the
    card route."""
    record, last = before_the_last_card(server.store.tables[table_id])
    server.store.tables[table_id] = record
    seat = {position: seat for seat, position in positions_from(record.dealer).items()}[last.position]

    def play_last():
        answer = server.client.post(
            f"{TABLES_PATH}/{table_id}{TABLE_CARD_SUFFIX}",
            json={
                "command_id": "card-last",
                "version": server.store.tables[table_id].version,
                "suit": SUIT_TOKENS[last.card.suit],
                "rank": RANK_TOKENS[last.card.rank],
            },
            headers={"origin": TEST_PUBLIC_ORIGIN, **people[seat - 1][0]},
        )
        server.client.cookies.clear()
        assert answer.status_code == 200, answer.text
        assert server.store.tables[table_id].hand is None

    return play_last


def last_card_played(server, table_id, people):
    twenty_nine_cards_played(server, table_id, people)()


class TestAfterAPlayedGame:
    def test_with_all_three_connected_no_next_hand_is_dealt_on_a_stream_opening_or_a_reconnect(self, server, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        with streams_of(server, table_id, people[:3]):
            last_card_played(server, table_id, people)
            ended = server.store.tables[table_id]
            advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)

            with streams_of(server, table_id, people[:3]):
                advance(server, time, NEXT_DEAL_PAUSE_SECONDS * 2)

        assert server.store.tables[table_id] == ended

    def test_a_member_away_at_the_last_card_keeps_the_chair_like_the_connected(self, server, hold, time):
        table_id, people = seated_three(server)
        server.client.cookies.clear()
        hold_seconds = hold.settings.chair_hold_seconds
        with streams_of(server, table_id, people[2:3]):
            pass
        with streams_of(server, table_id, people[:2]):
            advance(server, time, hold_seconds / 2)
            last_card_played(server, table_id, people)

            advance(server, time, hold_seconds * 2)
            assert occupied_seats(server, table_id) == {1, 2, 3}


class TestHoldWhenAPlayedGameEnds:
    def test_an_expiry_reaching_the_table_right_after_the_thirtieth_card_committed_frees_nothing(self, hold, time):
        store = OvertakenStore()
        server = Skat(lambda: hold, store=store, chair_clock=time.clock, chair_scheduler=time)
        with server.client:
            table_id, people = seated_three(server)
            with streams_of(server, table_id, people[:1]):
                pass
            server.client.cookies.clear()
            play_last = twenty_nine_cards_played(server, table_id, people)
            advance(server, time, hold.settings.chair_hold_seconds - 1)
            store.after_commit = partial(advance, server, time, 1)

            play_last()

            assert occupied_seats(server, table_id) == {1, 2, 3}
            advance(server, time, hold.settings.chair_hold_seconds * 2)
            assert occupied_seats(server, table_id) == {1, 2, 3}


class TestNextDealTrigger:
    """The stream's half of the next deal: its first view of a passed-in table asks for the deal."""

    @pytest.fixture
    def store(self):
        return FakeTableStore()

    @pytest.fixture
    def table(self, store):
        service = TableService(store, new_table_id=lambda: TableId("1" * 32))
        table_id = service.create(OPENER, CreateTable(command_id="command-1")).id
        service.sit(VISITOR, SitDown("command-2", table_id, 2), streaming())
        return service, table_id

    def passed_in(self, store, table_id):
        steps = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
        store.tables[table_id] = replace(store.tables[table_id], dealer=1, hand=None, progress=HandProgress(steps))

    def test_the_first_view_of_a_passed_in_table_asks_for_one_pause_and_a_later_view_asks_for_none(
        self, store, table, holding, deals
    ):
        service, table_id = table
        self.passed_in(store, table_id)

        async def scenario():
            stream = stream_of(holding, service, OPENER, table_id, heartbeat_seconds=SHORT_HEARTBEAT_SECONDS)
            await next_view(stream)
            assert deals.paused == [table_id]
            holding.wake_table(table_id)
            assert await next_item(stream) == IDLE_HEARTBEAT
            await stream.aclose()

        run_on_a_loop_of_its_own(scenario())

        assert deals.paused == [table_id]

    def test_the_first_view_of_a_pending_result_asks_for_the_deal_at_once_and_a_later_view_does_not(
        self, store, table, holding, time, deals
    ):
        service, table_id = table
        service.sit(CLEO, SitDown("command-3", table_id, 3), streaming())
        end_the_first_game(store, table_id)
        deals.dealt = False

        async def scenario():
            stream = stream_of(holding, service, OPENER, table_id, heartbeat_seconds=SHORT_HEARTBEAT_SECONDS)
            await next_view(stream)
            assert (len(deals.calls), time.pending) == (1, 0)
            holding.wake_table(table_id)
            assert await next_item(stream) == IDLE_HEARTBEAT
            await stream.aclose()

        run_on_a_loop_of_its_own(scenario())

        assert deals.calls == [(table_id, frozenset({OPENER.account_id}))]
