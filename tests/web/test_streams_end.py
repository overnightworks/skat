import asyncio
import json
from contextlib import nullcontext

import pytest
from logline import REQUEST_EVENT, Outcome

from skat.table.game_list import Standing
from skat.table.reacting import Reaction
from skat.table.records import EndReason, TableId
from skat.table.views import EndedView
from skat.web.ended_answer import ended_answer_of
from skat.web.lobby import LOBBY_EVENTS_PATH
from skat.web.presence import Presence
from skat.web.presence_commands import EmptyTable
from skat.web.presence_timers import PresenceTimers
from skat.web.streams import IDLE_HEARTBEAT, SourceMessage, StreamKind, StreamRefusal, messages_with_end_log
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from tests.support.attendance import streaming
from tests.support.fake_tables import in_memory_tables
from tests.support.idle_presence import (
    end_no_table,
    idle_agent_leases,
    idle_ask_pulse,
    idle_changes,
    idle_end_answers,
    idle_hold,
    idle_next_deal,
    idle_presence,
    idle_wakes,
    nothing_due,
    tell_no_standing,
)
from tests.support.in_memory_leases import InMemoryLeases
from tests.support.in_memory_reactions import InMemoryReactionLog
from tests.support.log_lines import lines_of, logged
from tests.support.seated_tables import BEN
from tests.web.support.skat import Skat, streams_of, unnamed_lines
from tests.web.support.streams import (
    SHORT_HEARTBEAT_SECONDS,
    EventsRoute,
    next_view,
    run_on_a_loop_of_its_own,
    stream_of,
)


def end_for_nobody(service, table_id):
    return service.server_steps().end_empty_table(TableId(table_id), nullcontext(streaming()), 0)


@pytest.fixture
def service():
    return in_memory_tables()


class TestAStreamOnAnEndingTable:
    def test_a_stream_whose_table_ends_sends_the_ended_view_and_then_stops(self, service, table_id):
        async def scenario():
            presence = idle_presence()
            stream = stream_of(presence, service, BEN, table_id)
            live = await next_view(stream)
            end_for_nobody(service, table_id)
            presence.wake_table(table_id)
            ended = await next_view(stream)
            with pytest.raises(StopAsyncIteration):
                await next_view(stream)
            return live, ended, (await presence.attendance(table_id)).streams

        live, ended, connected = run_on_a_loop_of_its_own(scenario())

        assert live.ended is None
        assert (ended.ended.reason, ended.ended.empty_seconds) == (EndReason.EMPTY, 0)
        assert ended.version == live.version + 1
        assert connected == frozenset()

    def test_a_stream_that_reads_an_ended_table_first_sends_it_and_stops(self, service, table_id):
        end_for_nobody(service, table_id)

        async def scenario():
            stream = stream_of(idle_presence(), service, BEN, table_id)
            ended = await next_view(stream)
            with pytest.raises(StopAsyncIteration):
                await next_view(stream)
            return ended

        assert run_on_a_loop_of_its_own(scenario()).ended is not None

    def test_a_stream_that_reads_an_ended_table_shows_no_reaction_thrown_before_it_ended(self, service, table_id):
        reactions = InMemoryReactionLog()
        asyncio.run(reactions.throw(table_id, "account-of-ben", Reaction.FIRE, 2))
        end_for_nobody(service, table_id)

        async def scenario():
            return await next_view(stream_of(idle_presence(), service, BEN, table_id, reactions=reactions))

        assert run_on_a_loop_of_its_own(scenario()).reactions == []


class TestTheStreamRoute:
    def test_an_ended_tables_stream_sends_one_message_without_chairs_and_ends(self, server, time, hold):
        headers, _ = server.member()
        table_id = server.create(headers).json()["id"]
        server.client.portal.call(time.advance, hold.settings.empty_table_seconds)

        with server.client.stream("GET", f"{TABLES_PATH}/{table_id}{TABLE_EVENTS_SUFFIX}", headers=headers) as s:
            lines = [line for line in s.iter_lines() if line.startswith("data: ")]

        assert len(lines) == 1
        assert time.pending == 0
        message = json.loads(lines[0].removeprefix("data: "))
        assert message["ended"] == {
            "reason": "empty",
            "empty_seconds": hold.settings.empty_table_seconds,
            "unplayed_days": None,
            "closed_by_name": None,
            "standings": None,
            "game_count": None,
        }
        assert (message["chairs"], message["hand"], message["result"], message["watchers"]) == ([], None, None, 0)


class TestAStreamWhoseArrivalWriteFails:
    def test_it_sends_nothing_and_fails_without_a_message_while_a_retry_writes_again(self, service, table_id):
        calls = []

        async def note(table, connected_accounts):
            calls.append(table)
            if len(calls) == 1:
                raise ConnectionError
            return False

        empty_table = EmptyTable(end_no_table, note, nothing_due, nothing_due)
        presence = Presence(
            idle_hold(),
            idle_next_deal(),
            empty_table,
            idle_ask_pulse(),
            idle_agent_leases(),
            idle_wakes(),
            InMemoryLeases(),
            idle_end_answers(),
            tell_no_standing,
            idle_changes(),
        )

        async def scenario():
            failed = stream_of(presence, service, BEN, table_id)
            with pytest.raises(ConnectionError):
                await next_view(failed)
            return await next_view(stream_of(presence, service, BEN, table_id))

        retried = run_on_a_loop_of_its_own(scenario())

        assert (len(calls), retried.ended) == (2, None)


class TestAnUnplayedEnd:
    DAYS = 1
    # The days pass in one advance; the pods look for due holds and pauses once an hour, as the unplayed sweep does, so
    # the fake clock does not run a store round every second of the days.
    SWEEP_EVERY_SECONDS = 3600

    @pytest.fixture
    def unplayed(self, sign_in_settings, time):
        skat = Skat(
            lambda: sign_in_settings(paused_table_days=self.DAYS),
            now=time.moment,
            chair_clock=time.clock,
            chair_scheduler=time,
            pod={
                "timers": PresenceTimers(
                    hold_sweep_every_seconds=self.SWEEP_EVERY_SECONDS,
                    pause_sweep_every_seconds=self.SWEEP_EVERY_SECONDS,
                )
            },
        )
        with skat.client:
            yield skat

    def test_an_open_page_and_the_old_link_say_that_nobody_played_for_the_days(self, unplayed, time):
        anna, ben, cleo = unplayed.member(), unplayed.member(), unplayed.member()
        table_id = unplayed.create(anna[0]).json()["id"]
        unplayed.sit(ben[0], table_id, 2, command_id="command-ben")
        unplayed.sit(cleo[0], table_id, 3, command_id="command-cleo")

        with streams_of(unplayed, table_id, [anna]) as (open_page,):
            unplayed.client.portal.call(time.advance, self.DAYS * 24 * 3600)
            message = next(open_page)

        old_link = unplayed.client.get(f"{TABLES_PATH}/{table_id}", headers=ben[0]).json()
        expected = {
            "reason": "unplayed",
            "empty_seconds": None,
            "unplayed_days": self.DAYS,
            "closed_by_name": None,
            "standings": None,
            "game_count": None,
        }
        assert (message["ended"], old_link["ended"]) == (expected, expected)
        assert (old_link["chairs"], old_link["hand"], old_link["watchers"]) == ([], None, 0)


class TestEveryEndOfATable:
    PLAYED = (Standing("anna", "Anna", 1, None, 120, 2, 1, 1), Standing("ben", "Ben", 2, None, -30, 1, 2, 2))

    @pytest.mark.parametrize(
        "ended",
        [
            pytest.param(EndedView(EndReason.EMPTY, 60, None, None, None, None), id="empty-without-games"),
            pytest.param(EndedView(EndReason.EMPTY, 60, None, None, PLAYED, 3), id="empty-with-games"),
            pytest.param(EndedView(EndReason.UNPLAYED, None, 2, None, None, None), id="unplayed-without-games"),
            pytest.param(EndedView(EndReason.UNPLAYED, None, 2, None, PLAYED, 3), id="unplayed-with-games"),
            pytest.param(EndedView(EndReason.CLOSED, None, None, "Anna", None, None), id="closed-without-games"),
            pytest.param(EndedView(EndReason.CLOSED, None, None, None, PLAYED, 3), id="closed-with-games"),
        ],
    )
    def test_the_answer_keeps_what_the_view_says(self, ended):
        answer = ended_answer_of(ended)

        assert (
            answer.reason,
            answer.empty_seconds,
            answer.unplayed_days,
            answer.closed_by_name,
            None if answer.standings is None else [each.seat for each in answer.standings],
            answer.game_count,
        ) == (
            ended.reason,
            ended.empty_seconds,
            ended.unplayed_days,
            ended.closed_by_name,
            None if ended.standings is None else [each.seat for each in ended.standings],
            ended.game_count,
        )


class ProducerFailedError(Exception):
    pass


async def ended_table():
    yield SourceMessage("the end", last=True)


def finishing():
    """A stream that ends without a message: the one message of `ended_table` is left out."""
    return (message async for message in ended_table() if not message.last)


async def failing():
    yield SourceMessage("one")
    raise ProducerFailedError


async def idle():
    yield IDLE_HEARTBEAT


def ended_lines(lines):
    return lines_of(lines, "stream.ended")


class TestTheEndLogOfAStream:
    @pytest.mark.parametrize(
        ("items", "stopped", "outcome", "reason"),
        [
            pytest.param(ended_table, False, Outcome.OK, None, id="ended-table"),
            pytest.param(finishing, False, Outcome.REFUSED, StreamRefusal.ADMISSION_LOST, id="refused-admission"),
            pytest.param(idle, True, Outcome.OK, None, id="shutdown"),
        ],
    )
    def test_a_stream_that_ends_by_itself_logs_one_line_with_how_it_ended(
        self, capsys, items, stopped, outcome, reason
    ):
        async def scenario():
            return [message async for message in messages_with_end_log(items(), lambda: stopped, StreamKind.LOBBY)]

        with logged(capsys) as lines:
            run_on_a_loop_of_its_own(scenario())

        assert [(line["outcome"], line.get("reason")) for line in ended_lines(lines)] == [(outcome, reason)]

    def test_a_stream_whose_producer_raises_logs_the_exception_type_and_passes_the_error_on(self, capsys):
        async def scenario():
            return [message async for message in messages_with_end_log(failing(), lambda: False, StreamKind.LOBBY)]

        producer_run = scenario()

        with logged(capsys) as lines, pytest.raises(ProducerFailedError):
            run_on_a_loop_of_its_own(producer_run)

        assert [(line["outcome"], line["error_type"]) for line in ended_lines(lines)] == [
            (Outcome.FAILED, "ProducerFailedError")
        ]

    def test_a_stream_closed_from_outside_logs_a_cancelled_end(self, capsys):
        async def scenario():
            stream = messages_with_end_log(idle(), lambda: False, StreamKind.LOBBY)
            await anext(stream)
            await stream.aclose()

        with logged(capsys) as lines:
            run_on_a_loop_of_its_own(scenario())

        assert [line["outcome"] for line in ended_lines(lines)] == [Outcome.CANCELLED]

    def test_the_line_names_the_kind_the_table_and_the_duration_and_nothing_a_stream_sent(self, capsys):
        async def scenario():
            stream = messages_with_end_log(ended_table(), lambda: False, StreamKind.TABLE, "table-id")
            return [message async for message in stream]

        with logged(capsys) as lines:
            run_on_a_loop_of_its_own(scenario())

        [line] = ended_lines(lines)
        assert (line["kind"], line["table_id"], line["duration_ms"] >= 0) == ("table", "table-id", True)
        assert "the end" not in str(line)


class TestTheEndLogAtTheRoutes(EventsRoute):
    def test_an_ended_tables_stream_logs_one_ok_line_with_its_table_id_on_the_trace_of_its_request(
        self, server, time, hold, capsys
    ):
        headers, _ = server.member()
        table_id = server.create(headers).json()["id"]
        server.client.portal.call(time.advance, hold.settings.empty_table_seconds)

        with logged(capsys) as lines, server.client.stream("GET", self.events(table_id), headers=headers) as answer:
            list(answer.iter_lines())

        (line,) = ended_lines(lines)
        (request,) = [each for each in lines_of(lines, REQUEST_EVENT) if each["route"].endswith(TABLE_EVENTS_SUFFIX)]
        assert (line["kind"], line["table_id"], line["outcome"]) == ("table", table_id, Outcome.OK)
        assert line["trace_id"] == request["trace_id"] is not None

    @pytest.mark.parametrize("kind", [StreamKind.TABLE, StreamKind.LOBBY])
    def test_a_stream_whose_session_ends_logs_one_refused_line(self, sign_in_settings, capsys, kind):
        skat = Skat(sign_in_settings, heartbeat_seconds=SHORT_HEARTBEAT_SECONDS)
        headers, member = skat.member()
        table_id = skat.create(headers).json()["id"]
        skat.client.cookies.clear()
        path = LOBBY_EVENTS_PATH if kind is StreamKind.LOBBY else self.events(table_id)

        with logged(capsys) as lines, skat.client.stream("GET", path, headers=headers) as answer:
            stream = unnamed_lines(answer.iter_lines())
            next(stream)
            skat.stores.sessions.delete_for_user(member.id)
            list(stream)

        assert [(line["kind"], line["outcome"], line["reason"]) for line in ended_lines(lines)] == [
            (kind.value, Outcome.REFUSED, StreamRefusal.ADMISSION_LOST)
        ]
