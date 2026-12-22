"""A seated person's free chair offers two keys on the new look: „Einladen“ shares the table's link, or copies it where
the browser has no share sheet, and „Agent rufen“, while the server shows the agents control, opens the agents' list.
A watcher keeps the one key that sits her down.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.table_menu import agents_panel
from tests.e2e.support.tables import SIT_DOWN, agent_mark_of, chair_of, open_new_table, plate_of, watch
from tests.support.sign_in_settings import A_CALLERS_GROUP

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

INVITE = text(SOURCE_LANGUAGE, "table.invite")
CALL_AGENT = text(SOURCE_LANGUAGE, "table.callAgent")
LINK_COPIED = text(SOURCE_LANGUAGE, "table.linkCopied")
INVITATION_WITHIN_SECONDS = 15
FREE_SEAT = 2
# A browser that offers a share sheet: the link it was asked to share is kept for the test to read.
OFFER_A_SHARE_SHEET = """(() => {
    window.sharedLinks = [];
    navigator.share = (data) => { window.sharedLinks.push(data.url); return Promise.resolve(); };
})()"""
# A browser without one, as every desktop Chromium on Linux is.
OFFER_NO_SHARE_SHEET = "delete Navigator.prototype.share; delete navigator.share"
# A share sheet the person closes without sharing.
CANCEL_THE_SHARE_SHEET = """(() => {
    navigator.share = () => {
        const cancelled = Promise.reject(new DOMException('cancelled', 'AbortError'));
        cancelled.catch(() => { window.shareCancelled = true; });
        return cancelled;
    };
})()"""


def key_of(person: Page, name: str) -> Locator:
    return chair_of(person, FREE_SEAT).get_by_role("button", name=name, exact=True)


def expect_the_keys_inside_the_room(person: Page, names: tuple[str, ...]) -> None:
    """Every key lies wholly inside the viewport, and no two keys cover one another."""
    boxes = []
    for name in names:
        box = key_of(person, name).bounding_box()
        assert box is not None
        boxes.append(box)
    room = person.viewport_size
    assert room is not None
    for box in boxes:
        assert box["x"] >= 0
        assert box["y"] >= 0
        assert box["x"] + box["width"] <= room["width"]
        assert box["y"] + box["height"] <= room["height"]
    first, *others = boxes
    for other in others:
        apart_across = first["x"] + first["width"] <= other["x"] or other["x"] + other["width"] <= first["x"]
        apart_down = first["y"] + first["height"] <= other["y"] or other["y"] + other["height"] <= first["y"]
        assert apart_across or apart_down


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_seated_person_shares_or_copies_the_link_from_a_free_chair_and_calls_an_agent_to_it(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    felix = record_page_errors(
        open_person(username="felix-invites", groups=(A_CALLERS_GROUP,), **form_factor), page_errors
    )
    path = open_new_table(felix, e2e_server)
    felix.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=e2e_server.base_url)
    anna = record_page_errors(open_person(username="anna-watches", **DESKTOP), page_errors)
    watch(anna, e2e_server, path)
    agent = ListeningAgent(e2e_server, member_of(felix).account.id, "Nova", "agent-subject-nova-free-chair")
    try:
        expect(key_of(felix, CALL_AGENT)).to_be_visible()
        expect_the_keys_inside_the_room(felix, (INVITE, CALL_AGENT))
        expect(key_of(anna, INVITE)).to_have_count(0)
        expect(key_of(anna, CALL_AGENT)).to_have_count(0)
        expect(key_of(anna, SIT_DOWN)).to_be_visible()

        felix.evaluate(OFFER_A_SHARE_SHEET)
        key_of(felix, INVITE).click()

        assert felix.evaluate("window.sharedLinks") == [f"{e2e_server.base_url}{path}"]

        felix.evaluate(CANCEL_THE_SHARE_SHEET)
        key_of(felix, INVITE).click()
        felix.wait_for_function("window.shareCancelled === true")

        expect(felix.get_by_text(LINK_COPIED)).to_have_count(0)

        felix.evaluate(OFFER_NO_SHARE_SHEET)
        key_of(felix, INVITE).click()

        expect(felix.get_by_text(LINK_COPIED).first).to_be_attached()
        assert felix.evaluate("navigator.clipboard.readText()") == f"{e2e_server.base_url}{path}"

        key_of(felix, CALL_AGENT).click()
        panel = agents_panel(felix)
        expect(panel).to_be_visible()
        panel.get_by_role("button", name=kit_text("agent.callLabel", name="Nova")).click()
        agent.accept(agent.invitation_within(felix, INVITATION_WITHIN_SECONDS))

        for person in (felix, anna):
            expect(plate_of(person, FREE_SEAT)).to_contain_text("Nova")
            expect(agent_mark_of(person, FREE_SEAT)).to_be_visible()
    finally:
        agent.close()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_seated_person_without_agents_to_call_finds_only_the_invite_on_the_free_chair(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    ben = record_page_errors(open_person(username="ben-invites", **form_factor), page_errors)
    open_new_table(ben, e2e_server)

    expect(key_of(ben, INVITE)).to_be_visible()
    expect_the_keys_inside_the_room(ben, (INVITE,))
    expect(key_of(ben, CALL_AGENT)).to_have_count(0)
