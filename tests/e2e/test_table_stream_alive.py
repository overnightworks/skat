import json
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import serving
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.tables import open_new_table, watch
from tests.support.polling import poll_until

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.edge import BehindEdge

RECONNECTING = text(SOURCE_LANGUAGE, "table.reconnecting")
HEARTBEAT_SECONDS = 0.5
IDLE_CUT_SECONDS = 2.0
# Both open streams of the test have beaten through the edge for three cut periods once it relayed this many pieces.
OPEN_STREAMS = 2
BEATS_RELAYED = OPEN_STREAMS * 3 * int(IDLE_CUT_SECONDS / HEARTBEAT_SECONDS)
BEATS_WITHIN_SECONDS = 60
# The edge answers 502 while Skat is down; the page's own retries reach Skat again within this wait.
EDGE_ANSWERED_SECONDS = 30
BACK_SECONDS = 30_000
# Records on the page whether the reconnecting line has been shown since the page started watching. Every look keeps
# the line in the page and changes only what it shows, its `hidden` attribute or its text, so the watch follows both.
WATCH_FOR_RECONNECTING = f"""() => {{
    window.reconnectingSeen = false;
    const check = () => {{
        for (const line of document.querySelectorAll('[role="status"]')) {{
            if (!line.hidden && line.textContent.includes({json.dumps(RECONNECTING)})) window.reconnectingSeen = true;
        }}
    }};
    new MutationObserver(check).observe(document.body, {{
        subtree: true,
        childList: true,
        characterData: true,
        attributes: true,
        attributeFilter: ["hidden"],
    }});
    check();
}}"""


# Skat beating its stream twice a second behind an edge that cuts a silence of two seconds.
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skat_server(edge=True, heartbeat_seconds=HEARTBEAT_SECONDS, idle_cut_seconds=IDLE_CUT_SECONDS),
]


def is_table_stream(url: str) -> bool:
    return TABLES_PATH in url and url.endswith(TABLE_EVENTS_SUFFIX)


def reconnecting_line(page: Page):
    return page.get_by_role("status").filter(has_text=RECONNECTING)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_idle_table_never_shows_reconnecting_though_the_edge_cuts_silent_streams(
    open_person: Callable[..., Page],
    behind_edge: BehindEdge,
    expected_request_failures: list[str],
    form_factor: dict[str, Any],
) -> None:
    server = behind_edge.server
    expected_request_failures.append(f"{server.base_url}{TABLES_PATH}/")
    person = open_person(server=server, **form_factor)
    path = open_new_table(person, server)
    watcher = open_person(server=server, **form_factor)
    stream_opens: list[str] = []
    watcher.on("request", lambda request: stream_opens.append(request.url) if is_table_stream(request.url) else None)
    watch(watcher, server, path)
    watcher.evaluate(WATCH_FOR_RECONNECTING)

    relayed_before = behind_edge.edge.chunks_relayed_to_clients
    poll_until(
        lambda: behind_edge.edge.chunks_relayed_to_clients - relayed_before >= BEATS_RELAYED,
        within=BEATS_WITHIN_SECONDS,
        pause=serving(watcher),
        what="the beats of both streams through the edge",
    )

    assert watcher.evaluate("window.reconnectingSeen") is False
    assert len(stream_opens) == 1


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
