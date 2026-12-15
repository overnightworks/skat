"""A reaction is thrown by anyone at a live table, seated or watching."""

from dataclasses import replace

import pytest

from skat.table.reacting import may_throw, throwing_seat
from skat.table.records import EndReason, HandProgress
from skat.table.views import EndedView, view_of
from tests.support.played_game import table_in

SEATED, WATCHER, STRANGER = "account-middlehand", "account-watcher", "account-stranger"


def view_for(account, *, ended=False):
    view = view_of(table_in(HandProgress()), account, frozenset((SEATED, WATCHER)))
    if ended:
        return replace(view, ended=EndedView(EndReason.CLOSED, None, None, None, None, None))
    return view


class TestWhoMayThrow:
    @pytest.mark.parametrize(
        ("account", "watching", "allowed"),
        [
            pytest.param(SEATED, False, True, id="a-seated-person-with-no-stream-open"),
            pytest.param(SEATED, True, True, id="a-seated-person-watching-too"),
            pytest.param(WATCHER, True, True, id="a-watcher"),
            pytest.param(STRANGER, False, False, id="a-stranger-with-the-table-closed"),
        ],
    )
    def test_anyone_who_sits_or_watches_may_throw(self, account, watching, allowed):
        assert may_throw(view_for(account), watching=watching) is allowed

    def test_nobody_may_throw_at_an_ended_table(self):
        assert may_throw(view_for(SEATED, ended=True), watching=True) is False

    def test_a_seated_person_throws_from_the_own_seat_and_a_watcher_from_none(self):
        views = [view_of(table_in(HandProgress()), account, frozenset()) for account in (SEATED, WATCHER)]

        assert [throwing_seat(view) for view in views] == [1, None]
