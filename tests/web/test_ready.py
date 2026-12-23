from dataclasses import replace

import pytest
from logline.testing import captured

from skat.engine.bidding import Pass
from skat.engine.deal import Position, next_dealer
from skat.table.records import HandProgress, Refusal
from skat.web.paused import PAUSED_TABLES_PATH
from skat.web.presence_line import PresenceTimer
from skat.web.ready import (
    TABLE_CONTINUES_SUFFIX,
    TABLE_NEW_SERIES_SUFFIX,
    TABLE_READY_SUFFIX,
    TABLE_STOP_CONTINUING_SUFFIX,
)
from skat.web.tables import TABLES_PATH
from tests.support.payload_cards import DEALER_SEAT, seated_three
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.web.support.presence import (
    FAILURE_NAMING_AN_ACCOUNT,
    OvertakenStore,
    end_the_first_game,
    failed_timers,
    occupied_seats,
    view_of_version,
)
from tests.web.support.series import agree_to_end, refuse_to_end
from tests.web.support.skat import FakeTime, Skat, advance, streams_of, three_seated_and_a_watcher

pytestmark = pytest.mark.integration

FIRST_RESULT = 1


WEITER_COMMAND_ID = "weiter-0001"


def weiter(server, headers, table_id, *, command_id=WEITER_COMMAND_ID, ordinal=FIRST_RESULT, series=1, **extra):
    answer = server.client.post(
        f"{TABLES_PATH}/{table_id}{TABLE_READY_SUFFIX}",
        json={"command_id": command_id, "ordinal": ordinal, "series": series, **extra},
        headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
    )
    server.client.cookies.clear()
    return answer


def says_word(server, headers, table_id, suffix, command_id):
    answer = server.client.post(
        f"{TABLES_PATH}/{table_id}{suffix}",
        json={"command_id": command_id},
        headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
    )
    server.client.cookies.clear()
    return answer


def standing_words(view):
    return [chair["continues"] for chair in view["chairs"]]


def marks(view):
    return [chair["ready"] for chair in view["chairs"]]


def stored_marks(server, table_id):
    return [chair.ready for chair in server.store.tables[table_id].chairs]


seated = pytest.fixture(name="seated")(three_seated_and_a_watcher)


class TestImmerWeiter:
    def test_a_person_s_word_marks_the_chair_ready_at_a_pending_result_and_shows_to_its_sitter_alone(
        self, server, seated
    ):
        table_id, people = seated
        end_the_first_game(server.store, table_id)

        answer = says_word(server, people[0][0], table_id, TABLE_CONTINUES_SUFFIX, "continues-0001")

        assert answer.status_code == 200, answer.text
        assert (marks(answer.json()), standing_words(answer.json())) == ([True, False, False], [True, False, False])
        assert stored_marks(server, table_id) == [True, False, False]
        another_view = says_word(server, people[1][0], table_id, TABLE_CONTINUES_SUFFIX, "continues-0002").json()
        assert standing_words(another_view) == [False, True, False]

    def test_the_last_other_tap_deals_the_next_hand_and_the_word_stays_for_the_chair(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id, 2)
        says_word(server, people[0][0], table_id, TABLE_CONTINUES_SUFFIX, "continues-0001")

        with streams_of(server, table_id, people[:3]):
            answer = weiter(server, people[2][0], table_id)
            after = server.store.tables[table_id]

        assert answer.status_code == 200, answer.text
        assert (after.hand is not None, [chair.continues for chair in after.chairs]) == (True, [True, False, False])

    def test_taking_the_word_back_brings_the_weiter_of_the_chair_back(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id)
        says_word(server, people[0][0], table_id, TABLE_CONTINUES_SUFFIX, "continues-0001")

        answer = says_word(server, people[0][0], table_id, TABLE_STOP_CONTINUING_SUFFIX, "stop-0001")

        assert answer.status_code == 200, answer.text
        assert (marks(answer.json()), standing_words(answer.json())) == ([False] * 3, [False] * 3)

    def test_a_watcher_s_word_is_refused_as_not_seated(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id)

        answer = says_word(server, people[3][0], table_id, TABLE_CONTINUES_SUFFIX, "continues-0003")

        assert (answer.status_code, answer.json()["reason"]) == (409, Refusal.NOT_SEATED)


class TestWeiter:
    def test_the_first_tap_marks_the_chair_for_every_viewer_bumps_the_version_once_and_deals_nothing(
        self, server, seated
    ):
        table_id, people = seated
        before = end_the_first_game(server.store, table_id)
        with streams_of(server, table_id, people) as streams:
            answer = weiter(server, people[0][0], table_id)

            assert answer.status_code == 200, answer.text
            assert answer.headers["cache-control"] == "no-store"
            assert marks(answer.json()) == [True, False, False]
            for messages in streams:
                view = view_of_version(messages, before.version + 1)
                assert (marks(view), view["hand"], view["result"]["ordinal"]) == (
                    [True, False, False],
                    None,
                    FIRST_RESULT,
                )
        after = server.store.tables[table_id]
        assert (after.version, after.hand) == (before.version + 1, None)

    def test_the_third_tap_with_all_connected_deals_at_once_and_clears_every_mark(self, server, seated):
        table_id, people = seated
        before = end_the_first_game(server.store, table_id, 1, 2)
        with streams_of(server, table_id, people) as streams:
            answer = weiter(server, people[2][0], table_id)

            assert answer.status_code == 200, answer.text
            after = server.store.tables[table_id]
            assert after.version == before.version + 2
            assert (after.dealer, stored_marks(server, table_id)) == (next_dealer(DEALER_SEAT), [False] * 3)
            for messages in streams:
                view = view_of_version(messages, after.version)
                assert (marks(view), view["result"]) == ([False] * 3, None)
                assert view["hand"] is not None

    def test_a_standing_end_proposal_holds_the_deal_the_third_tap_makes_until_a_no_ends_it(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id, 2, 3)
        with streams_of(server, table_id, people):
            agree_to_end(server, people[0][0], table_id, "agree-0001")
            weiter(server, people[0][0], table_id)
            held = server.store.tables[table_id]

            refused = refuse_to_end(server, people[1][0], table_id, "refuse-0001")

        assert (held.hand, held.series.end_proposal.proposer) == (None, 1)
        assert (refused.status_code, server.store.tables[table_id].hand is not None) == (200, True)

    def test_a_tap_after_the_deal_deals_nothing_more(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id, 1, 2)
        with streams_of(server, table_id, people[:3]):
            weiter(server, people[2][0], table_id)
            dealt = server.store.tables[table_id]

            late = weiter(server, people[1][0], table_id, command_id="weiter-late")

        assert (late.status_code, late.json()["reason"]) == (409, Refusal.NO_RESULT)
        assert server.store.tables[table_id] == dealt

    def test_a_second_tap_from_a_ready_chair_is_accepted_and_changes_nothing(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id)
        weiter(server, people[0][0], table_id)
        marked = server.store.tables[table_id]

        again = weiter(server, people[0][0], table_id, command_id="weiter-other-tab")

        assert again.status_code == 200, again.text
        assert marks(again.json()) == [True, False, False]
        assert server.store.tables[table_id] == marked

    @pytest.mark.parametrize(
        ("state", "seat", "ordinal", "reason"),
        [
            pytest.param("result", 1, FIRST_RESULT + 1, Refusal.STALE_RESULT, id="another-result"),
            pytest.param("hand", 1, FIRST_RESULT, Refusal.NO_RESULT, id="a-hand-runs"),
            pytest.param("passed-in", 1, FIRST_RESULT, Refusal.NO_RESULT, id="a-passed-in-hand"),
            pytest.param("result", 4, FIRST_RESULT, Refusal.NOT_SEATED, id="a-watcher"),
        ],
    )
    def test_a_refused_tap_names_its_reason_and_changes_nothing(self, server, seated, state, seat, ordinal, reason):
        table_id, people = seated
        if state == "result":
            end_the_first_game(server.store, table_id)
        elif state == "passed-in":
            steps = (Pass(Position.MIDDLEHAND), Pass(Position.REARHAND), Pass(Position.FOREHAND))
            record = server.store.tables[table_id]
            server.store.tables[table_id] = replace(record, hand=None, progress=HandProgress(steps))
        before = server.store.tables[table_id]

        answer = weiter(server, people[seat - 1][0], table_id, ordinal=ordinal)

        assert (answer.status_code, answer.json()["reason"]) == (409, reason)
        assert server.store.tables[table_id] == before

    def test_a_tap_naming_another_series_is_refused_and_changes_nothing(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id)
        record = server.store.tables[table_id]
        server.store.tables[table_id] = replace(record, series=replace(record.series, number=2))
        before = server.store.tables[table_id]

        answer = weiter(server, people[0][0], table_id, series=1)

        assert (answer.status_code, answer.json()["reason"]) == (409, Refusal.STALE_SERIES)
        assert server.store.tables[table_id] == before
        assert weiter(server, people[0][0], table_id, command_id="weiter-current", series=2).status_code == 200
        assert stored_marks(server, table_id) == [True, False, False]

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param({"ordinal": "1"}, id="ordinal-as-text"),
            pytest.param({"ordinal": FIRST_RESULT - 1}, id="ordinal-below-the-first"),
            pytest.param({"seat": 1}, id="names-a-chair"),
            pytest.param({"series": "1"}, id="series-as-text"),
            pytest.param({"series": 0}, id="series-below-the-first"),
        ],
    )
    def test_refuses_a_malformed_request_and_writes_nothing(self, server, seated, body):
        table_id, people = seated
        before = end_the_first_game(server.store, table_id)

        answer = weiter(server, people[0][0], table_id, **body)

        assert answer.status_code == 422
        assert server.store.tables[table_id] == before

    @pytest.mark.parametrize(
        ("suffix", "body"),
        [
            pytest.param(TABLE_READY_SUFFIX, {"ordinal": FIRST_RESULT}, id="weiter"),
            pytest.param(TABLE_NEW_SERIES_SUFFIX, {"settings": 0}, id="neue-serie"),
        ],
    )
    def test_a_tap_that_names_no_series_is_refused_and_writes_nothing(self, server, seated, suffix, body):
        table_id, people = seated
        before = end_the_first_game(server.store, table_id)

        answer = server.client.post(
            f"{TABLES_PATH}/{table_id}{suffix}",
            json={"command_id": WEITER_COMMAND_ID, **body},
            headers={"origin": TEST_PUBLIC_ORIGIN, **people[0][0]},
        )

        assert answer.status_code == 422
        assert server.store.tables[table_id] == before

    def test_an_unknown_table_is_not_found(self, server, seated):
        _, people = seated

        assert weiter(server, people[0][0], "0" * 32).status_code == 404

    def test_standing_up_takes_back_only_the_own_mark(self, server, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id, 1, 2, 3)

        answer = server.stand(people[0][0], table_id)
        server.client.cookies.clear()

        assert answer.status_code == 200, answer.text
        assert (occupied_seats(server, table_id), stored_marks(server, table_id)) == ({2, 3}, [False, True, True])


class TestRetry:
    def test_a_deal_lost_after_the_commit_follows_the_retry_and_a_further_retry_deals_nothing(self, hold, time):
        store = OvertakenStore()
        server = Skat(lambda: hold, store=store, chair_clock=time.clock, chair_scheduler=time)

        def store_goes_down():
            raise ConnectionError(FAILURE_NAMING_AN_ACCOUNT)

        with server.client:
            table_id, people = seated_three(server)
            server.client.cookies.clear()
            before = end_the_first_game(server.store, table_id, 1, 2)
            with streams_of(server, table_id, people[:3]):
                store.after_commit_of_command = (
                    WEITER_COMMAND_ID,
                    lambda: setattr(store, "meanwhile", store_goes_down),
                )
                with captured("skat") as logs:
                    first = weiter(server, people[2][0], table_id)
                assert first.status_code == 200, first.text
                assert store.tables[table_id].hand is None
                assert failed_timers(logs) == [(PresenceTimer.NEXT_DEAL, "warning")]

                retried = weiter(server, people[2][0], table_id)
                dealt = store.tables[table_id]
                again = weiter(server, people[2][0], table_id)

        assert (retried.status_code, again.status_code) == (200, 200)
        assert (dealt.version, dealt.hand is not None) == (before.version + 2, True)
        assert store.tables[table_id] == dealt


class TestAway:
    def test_an_away_member_delays_the_deal_until_their_stream_opens(self, server, seated):
        table_id, people = seated
        before = end_the_first_game(server.store, table_id, 1, 3)
        with streams_of(server, table_id, [people[0], people[2]]):
            weiter(server, people[1][0], table_id)
            assert server.store.tables[table_id].hand is None

            with streams_of(server, table_id, people[1:2]):
                after = server.store.tables[table_id]

        assert (after.version, after.hand is not None) == (before.version + 2, True)

    def test_an_away_member_s_hold_frees_nothing_between_games_and_deals_nothing(self, server, hold, time, seated):
        table_id, people = seated
        end_the_first_game(server.store, table_id, 1, 2, 3)
        with streams_of(server, table_id, people[:1]):
            pass
        with streams_of(server, table_id, people[1:3]):
            advance(server, time, hold.settings.chair_hold_seconds + 1)

            assert occupied_seats(server, table_id) == {1, 2, 3}
            assert stored_marks(server, table_id) == [True, True, True]
            assert server.store.tables[table_id].hand is None


class TestSitDuringAResult:
    @pytest.mark.parametrize(
        ("ready_before", "deals"),
        [pytest.param((1, 2), True, id="the-others-ready"), pytest.param((1,), False, id="one-other-not-ready")],
    )
    def test_the_sitter_counts_as_ready_and_the_deal_follows_once_all_are(self, server, seated, ready_before, deals):
        table_id, people = seated
        end_the_first_game(server.store, table_id, *ready_before)
        server.stand(people[2][0], table_id)
        server.client.cookies.clear()
        stood = server.store.tables[table_id]
        with streams_of(server, table_id, [people[0], people[1], people[3]]):
            answer = server.sit(people[3][0], table_id, 3, command_id="command-sit-dora")
            server.client.cookies.clear()

        after = server.store.tables[table_id]
        assert answer.status_code == 200, answer.text
        assert answer.json()["hand"] is None
        assert answer.json()["chairs"][2]["ready"] is True
        assert (after.hand is not None, after.version) == (deals, stood.version + 1 + deals)


def test_a_restart_with_three_marks_deals_once_when_the_streams_reopen(sign_in_settings):
    settings = sign_in_settings()
    time = FakeTime()
    before_restart = Skat(lambda: settings, chair_clock=time.clock, chair_scheduler=time)
    with before_restart.client:
        table_id, people = seated_three(before_restart)
        before = end_the_first_game(before_restart.store, table_id, 1, 2, 3)

    after_restart = Skat(
        lambda: settings,
        store=before_restart.store,
        stores=before_restart.stores,
        chair_clock=time.clock,
        chair_scheduler=time,
    )
    with after_restart.client:
        with streams_of(after_restart, table_id, people[:3]):
            dealt = after_restart.store.tables[table_id]
        with streams_of(after_restart, table_id, people[:3]):
            pass

    assert (dealt.version, dealt.hand is not None) == (before.version + 1, True)
    assert after_restart.store.tables[table_id] == dealt


def test_a_restart_with_everyone_away_keeps_every_holders_listed_table_past_the_startup_holds_and_deals_at_weiter(hold):
    before_time = FakeTime()
    before_restart = Skat(lambda: hold, chair_clock=before_time.clock, chair_scheduler=before_time)
    with before_restart.client:
        table_id, people = seated_three(before_restart)
        before = end_the_first_game(before_restart.store, table_id)
    time = FakeTime()
    after_restart = Skat(
        lambda: hold,
        store=before_restart.store,
        stores=before_restart.stores,
        chair_clock=time.clock,
        chair_scheduler=time,
    )
    with after_restart.client:
        advance(after_restart, time, hold.settings.chair_hold_seconds + 1)
        kept = occupied_seats(after_restart, table_id)
        listed = {}
        for seat, (headers, _) in enumerate(people[:3], start=1):
            answer = after_restart.client.get(PAUSED_TABLES_PATH, headers=headers)
            after_restart.client.cookies.clear()
            listed[seat] = answer.json()["tables"]
        with streams_of(after_restart, table_id, people[:3]):
            for seat, (headers, _) in enumerate(people[:3], start=1):
                weiter(after_restart, headers, table_id, command_id=f"weiter-{seat}")
            dealt = after_restart.store.tables[table_id]

    assert kept == {1, 2, 3}
    for seat, tables in listed.items():
        (entry,) = tables
        assert entry["id"] == table_id
        assert [chair["is_mine"] for chair in entry["chairs"]] == [chair == seat for chair in (1, 2, 3)]
    assert (dealt.version, dealt.hand is not None) == (before.version + 3 + 1, True)
