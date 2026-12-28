from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import serving
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.tables import open_new_table
from tests.support.polling import poll_until

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.edge import BehindEdge

RECONNECTING = text(SOURCE_LANGUAGE, "table.reconnecting")
# The edge answers 502 while Skat is down; the page's own retries reach Skat again within this wait.
EDGE_ANSWERED_SECONDS = 30
BACK_SECONDS = 30_000


pytestmark = [pytest.mark.e2e, pytest.mark.skat_server(edge=True)]


def reconnecting_line(page: Page):
    return page.get_by_role("status").filter(has_text=RECONNECTING)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_page_that_met_a_502_while_skat_was_down_reconnects_by_itself(
    open_person: Callable[..., Page],
    behind_edge: BehindEdge,
    expected_request_failures: list[str],
    form_factor: dict[str, Any],
) -> None:
    server = behind_edge.server
    expected_request_failures.append(f"{server.base_url}{TABLES_PATH}/")
    person = open_person(server=server, **form_factor)
    open_new_table(person, server)
    person.evaluate("window.sameDocument = true")

    bad_gateways_before = behind_edge.edge.bad_gateways
    server.stop()
    poll_until(
        lambda: behind_edge.edge.bad_gateways > bad_gateways_before,
        within=EDGE_ANSWERED_SECONDS,
        pause=serving(person),
        what="the edge's 502 while Skat was down",
    )
    expect(reconnecting_line(person)).to_be_visible(timeout=BACK_SECONDS)
    server.start()

    expect(reconnecting_line(person)).to_have_count(0, timeout=BACK_SECONDS)
    assert person.evaluate("window.sameDocument") is True
