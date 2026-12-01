from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import expect

from skat.engine.bidding import VALID_BIDS
from skat.table.auction import AuctionAction
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import dealt_table, duel_as_read_by, standing_bid_read_aloud, step
from tests.e2e.support.browser import abort_request
from tests.e2e.support.people import DESKTOP
from tests.e2e.support.tables import RECONNECT_MILLISECONDS
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

LOWEST_BID, SECOND_BID = VALID_BIDS[:2]
RECONNECTING = text(SOURCE_LANGUAGE, "table.reconnecting")


def test_a_seat_whose_stream_dropped_shows_the_auction_as_it_stands_and_follows_what_is_said_after(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    expected_request_failures: list[str],
) -> None:
    # The stream the test refuses is the console error the browser logs, so only script errors are recorded.
    expected_request_failures.append(f"{e2e_server.base_url}{TABLES_PATH}/")
    table = dealt_table(open_person, e2e_server, page_errors, DESKTOP, console=False)
    away = table.rearhand
    events = f"**{TABLES_PATH}/*{TABLE_EVENTS_SUFFIX}"

    away.route(events, abort_request)
    let_it_move(away)
    expect(away.get_by_role("status").filter(has_text=RECONNECTING)).to_be_visible()
    expect(away.get_by_text(duel_as_read_by(table, away, "middlehand", "forehand"), exact=True)).to_have_count(1)
    step(table.middlehand, table, AuctionAction.BID, LOWEST_BID)
    step(table.forehand, table, AuctionAction.PASS)

    away.unroute(events, abort_request)

    expect(standing_bid_read_aloud(away)).to_have_text(str(LOWEST_BID), timeout=RECONNECT_MILLISECONDS)
    expect(away.get_by_text(duel_as_read_by(table, away, "rearhand", "middlehand"), exact=True)).to_have_count(1)

    step(table.rearhand, table, AuctionAction.BID, SECOND_BID)

    expect(standing_bid_read_aloud(away)).to_have_text(str(SECOND_BID))
    assert page_errors == []
