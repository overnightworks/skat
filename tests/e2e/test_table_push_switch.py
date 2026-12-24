"""The sound panel's switch for push while Skat is closed: a tap subscribes this device and Skat rings it once, off and
signing out remove it, and what Skat or the browser refuses leaves the switch off, as does a browser without push. The
browser's line to its maker is stood in for; the page, the store route, the push, the worker and the notification are
real.
"""

import json
import secrets
from typing import TYPE_CHECKING, Any, NamedTuple
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from skat.web.constants import LOGOUT_PATH
from skat.web.web_push import WEB_PUSH_SUBSCRIPTIONS_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors, serving
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.notifications import (
    SHOWN_NOTIFICATIONS,
    WAIT_SECONDS,
    push_delivery,
    shown_after,
)
from tests.e2e.support.notifications import browser as browser
from tests.e2e.support.table_menu import ACCOUNT, menu_button
from tests.e2e.support.tables import (
    expect_the_table_shown,
    open_from_the_page,
    open_new_table,
    open_start_page,
)
from tests.support.polling import poll_until
from tests.support.push_service import Device
from tests.support.signed_in import signed_in_member

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator, Page, Response, Route

    from tests.e2e.support.server import RunningServer
    from tests.support.push_service import Push
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

SOUND = text(SOURCE_LANGUAGE, "sound.panelName")
SWITCH = text(SOURCE_LANGUAGE, "sound.push")
ONLY_A_TEST = text(SOURCE_LANGUAGE, "sound.pushTest")
FAILED = text(SOURCE_LANGUAGE, "sound.pushFailed")
BLOCKED = text(SOURCE_LANGUAGE, "sound.pushBlocked")
UNSUPPORTED = text(SOURCE_LANGUAGE, "sound.pushUnsupported")
LOG_OUT = kit_text("account.logOut")
ACCEPTED_ENDPOINT = "https://fcm.googleapis.com/fcm/send/"
UNKNOWN_ENDPOINT = "https://push.example/send/"
# The browser's push manager as its maker's line would leave it: it subscribes only with Skat's key and keeps its own
# subscription, so a reload finds it again. The permission question is counted on its way to the browser.
BROWSER_PUSH = """([skatKey, endpoint, keys]) => {
    const STORED = "test.browserPush";
    const held = () => {
        const record = localStorage.getItem(STORED);
        if (record === null) return null;
        const { endpoint, keys } = JSON.parse(record);
        return {
            endpoint,
            toJSON: () => ({ endpoint, expirationTime: null, keys }),
            unsubscribe: async () => {
                localStorage.removeItem(STORED);
                return true;
            },
        };
    };
    PushManager.prototype.getSubscription = async () => held();
    PushManager.prototype.subscribe = async (options) => {
        if (options.applicationServerKey !== skatKey || options.userVisibleOnly !== true) {
            throw new DOMException("the key is not Skat's", "InvalidAccessError");
        }
        localStorage.setItem(STORED, JSON.stringify({ endpoint, keys }));
        return held();
    };
    window.permissionQuestions = 0;
    if ("Notification" in window) {
        const ask = Notification.requestPermission.bind(Notification);
        Notification.requestPermission = () => {
            window.permissionQuestions += 1;
            return ask();
        };
    }
}"""
# What the page keeps of push, and what the browser's double holds.
KEPT = """() => Object.keys(localStorage)
    .filter((key) => key.startsWith("skat.webPush") || key === "test.browserPush")"""


class Person(NamedTuple):
    page: Page
    device: Device
    endpoint: str
    # The requests of the page to the store route, as method and status.
    stored: list[tuple[str, int]]


def answer_notifications(page: Page, server: RunningServer, permission: str) -> None:
    """What the person has decided about Skat's notifications, before the page is there."""
    if permission == "granted":
        page.context.grant_permissions(["notifications"], origin=server.base_url)
        return
    # Playwright grants only; a denial goes through the browser's own protocol, for this person's context.
    devtools = page.context.new_cdp_session(page)
    context = devtools.send("Target.getTargetInfo")["targetInfo"]["browserContextId"]
    devtools.send(
        "Browser.setPermission",
        {
            "permission": {"name": "notifications"},
            "setting": permission,
            "origin": server.base_url,
            "browserContextId": context,
        },
    )


def person_at_a_table(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    *,
    permission: str = "granted",
    endpoint_prefix: str = ACCEPTED_ENDPOINT,
    console: bool = True,
    before_the_page: str | None = None,
) -> Person:
    page = record_page_errors(open_person(), page_errors, console=console)
    # The full Chromium asks for an icon at Skat's root, which Skat's pages do not declare.
    page.context.route(f"{server.base_url}/favicon.ico", lambda route: route.fulfill(status=204))
    answer_notifications(page, server, permission)
    device = Device()
    endpoint = f"{endpoint_prefix}{secrets.token_urlsafe(12)}"
    arguments = json.dumps([server.push_service.public_key, endpoint, device.keys])
    page.add_init_script(script=f"({BROWSER_PUSH})({arguments})")
    if before_the_page is not None:
        page.add_init_script(script=before_the_page)
    stored: list[tuple[str, int]] = []

    def note(response: Response) -> None:
        if WEB_PUSH_SUBSCRIPTIONS_PATH in response.url:
            stored.append((response.request.method, response.status))

    page.on("response", note)
    open_new_table(page, server)
    return Person(page, device, endpoint, stored)


def open_the_panel(page: Page) -> Locator:
    """The sound panel's push switch, with the panel opened."""
    page.get_by_role("button", name=SOUND, exact=True).click()
    return page.get_by_role("dialog", name=SOUND).get_by_role("switch", name=SWITCH)


def pushes_to(server: RunningServer, person: Person) -> list[Push]:
    return [push for push in server.push_service.pushes if push.url == person.endpoint]


def confirming_push(server: RunningServer, person: Person) -> Push:
    return poll_until(
        lambda: next(iter(pushes_to(server, person)), None),
        within=WAIT_SECONDS,
        what="the confirming push",
        pause=serving(person.page),
    )


def expect_the_switch(switch: Locator, *, on: bool, note: str) -> None:
    expect(switch).to_be_checked(checked=on)
    expect(switch).to_have_accessible_description(note)


def test_a_tap_subscribes_the_device_and_off_removes_it_again(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    person = person_at_a_table(open_person, e2e_server, page_errors)
    page = person.page
    switch = open_the_panel(page)
    expect_the_switch(switch, on=False, note=ONLY_A_TEST)
    assert page.evaluate("() => window.permissionQuestions") == 0
    assert page.evaluate("async () => (await navigator.serviceWorker.getRegistrations()).length") == 0
    assert page.evaluate(KEPT) == []
    assert person.stored == []
    devtools = page.context.new_cdp_session(page)
    wait_until_shown = shown_after(page, devtools)
    deliver = push_delivery(page, devtools)

    switch.click()

    expect_the_switch(switch, on=True, note=ONLY_A_TEST)
    assert page.evaluate("() => window.permissionQuestions") == 1
    push = confirming_push(e2e_server, person)
    assert push.faults == ()
    deliver(json.dumps(person.device.reads(push)))
    wait_until_shown()
    assert [(shown["title"], shown["body"]) for shown in page.evaluate(SHOWN_NOTIFICATIONS)] == [
        (text(SOURCE_LANGUAGE, "app.name"), text(SOURCE_LANGUAGE, "push.confirmation"))
    ]

    with page.expect_response(lambda response: WEB_PUSH_SUBSCRIPTIONS_PATH in response.url):
        page.reload()
    switch = open_the_panel(page)
    expect_the_switch(switch, on=True, note=ONLY_A_TEST)
    assert len(pushes_to(e2e_server, person)) == 1

    switch.click()

    expect_the_switch(switch, on=False, note=ONLY_A_TEST)
    assert person.stored[-1] == ("DELETE", 204)
    assert page.evaluate(KEPT) == []


def test_signing_out_removes_the_row_before_the_session_ends_and_push_is_off_after_signing_in_again(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    # The page that leaves for the sign-in loses its stream; only its script errors are judged.
    person = person_at_a_table(open_person, e2e_server, page_errors, console=False)
    page = person.page
    table = page.url
    switch = open_the_panel(page)
    switch.click()
    expect_the_switch(switch, on=True, note=ONLY_A_TEST)
    page.keyboard.press("Escape")

    def end_the_session_at_the_issuer(route: Any) -> None:
        route.fulfill(content_type="text/html", body="<!doctype html><title>signed out</title>")

    page.route(e2e_server.issuer.discovered("end_session_endpoint"), end_the_session_at_the_issuer)
    order: list[tuple[str, str]] = []
    page.on(
        "request",
        lambda request: order.append((request.method, request.url.removeprefix(e2e_server.base_url))),
    )
    menu_button(page, ACCOUNT).click()

    page.get_by_role("button", name=LOG_OUT).click()
    # The issuer's page has to stand before the test goes on, or its navigation interrupts the test's own.
    page.wait_for_url(e2e_server.issuer.discovered("end_session_endpoint"))

    assert person.stored[-1] == ("DELETE", 204)
    removal = next(index for index, (method, _) in enumerate(order) if method == "DELETE")
    assert removal < order.index(("POST", LOGOUT_PATH))
    member = member_of(page)
    again = signed_in_member(e2e_server.stores, e2e_server.config, account=member.account)
    page.context.add_cookies(again.session.browser_cookies(e2e_server.host))
    person.stored.clear()
    page.goto(table)

    switch = open_the_panel(page)

    expect_the_switch(switch, on=False, note=ONLY_A_TEST)
    assert page.evaluate(KEPT) == []
    assert person.stored == []


def test_a_subscription_skat_refuses_leaves_the_switch_off_with_its_sentence(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    # The browser logs the refused request itself.
    person = person_at_a_table(open_person, e2e_server, page_errors, endpoint_prefix=UNKNOWN_ENDPOINT, console=False)
    switch = open_the_panel(person.page)

    switch.click()

    expect_the_switch(switch, on=False, note=FAILED)
    assert person.stored == [("PUT", 422)]
    assert person.page.evaluate(KEPT) == []
    assert page_errors == []


def reload_the_table(page: Page, _server: RunningServer, _table: str) -> None:
    page.reload()


def leave_for_the_start_page(page: Page, server: RunningServer, table: str) -> None:
    open_start_page(page, server)
    open_from_the_page(page, server, urlsplit(table).path)
    expect_the_table_shown(page)


@pytest.mark.parametrize(
    "leave",
    [
        pytest.param(reload_the_table, id="reloaded"),
        pytest.param(leave_for_the_start_page, id="left-for-another-page"),
    ],
)
def test_a_page_left_while_the_store_waits_leaves_the_tap_to_the_next_visit(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    leave: Callable[[Page, RunningServer, str], None],
) -> None:
    # The page that is left loses its stream; only its script errors are judged.
    person = person_at_a_table(open_person, e2e_server, page_errors, console=False)
    page = person.page
    table = page.url
    stores = f"{e2e_server.base_url}{WEB_PUSH_SUBSCRIPTIONS_PATH}"
    held: list[Route] = []
    page.route(stores, lambda route: held.append(route))
    open_the_panel(page).click()
    poll_until(lambda: held, within=WAIT_SECONDS, what="the store request", pause=serving(page))

    page.unroute(stores)
    leave(page, e2e_server, table)

    expect_the_switch(open_the_panel(page), on=True, note=ONLY_A_TEST)


def test_a_denied_permission_greys_the_switch_and_passes_no_tap_on(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    person = person_at_a_table(open_person, e2e_server, page_errors, permission="denied")
    switch = open_the_panel(person.page)
    expect_the_switch(switch, on=False, note=BLOCKED)
    expect(switch).to_have_attribute("aria-disabled", "true")

    switch.focus()
    person.page.keyboard.press("Space")

    expect_the_switch(switch, on=False, note=BLOCKED)
    assert person.page.evaluate("() => window.permissionQuestions") == 0
    assert page_errors == []


def test_a_browser_without_push_shows_the_greyed_switch_with_its_reason_and_asks_and_stores_nothing(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    person = person_at_a_table(open_person, e2e_server, page_errors, before_the_page="delete window.Notification")

    switch = open_the_panel(person.page)

    expect_the_switch(switch, on=False, note=UNSUPPORTED)
    expect(switch).to_have_attribute("aria-disabled", "true")
    switch.focus()
    expect(switch).to_be_focused()
    person.page.keyboard.press("Space")
    expect_the_switch(switch, on=False, note=UNSUPPORTED)
    assert person.page.evaluate("async () => (await navigator.serviceWorker.getRegistrations()).length") == 0
    assert person.page.evaluate(KEPT) == []
    assert person.stored == []
    assert page_errors == []
