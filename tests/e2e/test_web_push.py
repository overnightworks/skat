"""A browser's full build shows the push Skat sends a device, through Skat's service worker: the store route, the
encrypted push, the worker and the notification are real, and only the browser's line to its maker is stood in for.
"""

import json
import os
import secrets
from typing import TYPE_CHECKING, Any, NamedTuple

import pytest

from skat.web.constants import SERVICE_WORKER_PATH
from skat.web.web_push import WEB_PUSH_SUBSCRIPTIONS_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import serving
from tests.e2e.support.server import LOOPBACK_HOST
from tests.support.polling import poll_until
from tests.support.push_service import Device

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from playwright.sync_api import Browser, CDPSession, Page, Worker

    from tests.e2e.support.server import RunningServer
    from tests.support.push_service import Push

pytestmark = pytest.mark.e2e

WAIT_SECONDS = 10
SHOWN_NOTIFICATIONS = """async () => {
    const registration = await navigator.serviceWorker.ready;
    const shown = await registration.getNotifications();
    return shown.map(({ title, body, tag, data }) => ({ title, body, tag, data }));
}"""
# Work a worker does not hand to `waitUntil` may be cut off with the worker, which a test cannot bring about.
RECORD_WAITED = """() => {
    self.waited = [];
    const waitUntil = ExtendableEvent.prototype.waitUntil;
    ExtendableEvent.prototype.waitUntil = function (work) {
        self.waited.push(this.type);
        return waitUntil.call(this, work);
    };
}"""
# No test can bring this worker a new version or, as it controls no page, a request, so their events are raised in it.
INSTALL_AND_REQUEST = """() => {
    let tookOver = false;
    let answered = false;
    self.skipWaiting = () => {
        tookOver = true;
        return Promise.resolve();
    };
    self.dispatchEvent(new ExtendableEvent("install"));
    const request = new FetchEvent("fetch", { request: new Request("/") });
    request.respondWith = () => {
        answered = true;
    };
    self.dispatchEvent(request);
    return { tookOver, answered };
}"""
# A browser lets a worker focus and open windows only after a person's own tap, which no test can give, so these two
# calls are recorded in the worker instead and the tap is raised there.
TAP_THE_NOTIFICATION = """async () => {
    const calls = [];
    self.tapCalls = calls;
    WindowClient.prototype.focus = function () {
        calls.push(["focused", this.url]);
        return Promise.resolve(this);
    };
    self.clients.openWindow = (address) => {
        calls.push(["opened", address]);
        return Promise.resolve(null);
    };
    const [notification] = await self.registration.getNotifications();
    self.dispatchEvent(new NotificationEvent("notificationclick", { notification }));
}"""


@pytest.fixture(scope="module")
def browser(launch_browser: Callable[..., Browser], browser_type_launch_args: dict[str, Any]) -> Iterator[Browser]:
    """The full Chromium, for the headless shell shows no notification. It reaches no session bus, so a test's
    notification pops up on no desktop, and it finds no host but loopback, for its own background services would
    otherwise call their maker.
    """
    loopback_only = f"--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE {LOOPBACK_HOST}"
    full = launch_browser(
        channel="chromium",
        args=[*browser_type_launch_args["args"], loopback_only],
        env={**os.environ, "DBUS_SESSION_BUS_ADDRESS": "disabled:"},
    )
    yield full
    full.close()


def shown_after(page: Page, devtools: CDPSession) -> Callable[[], object]:
    """Waits for the browser to have shown a notification. Chromium drops from its list a notification it is still
    showing while the list is read, so nothing reads it before.
    """
    events: list[str] = []
    devtools.on(
        "BackgroundService.backgroundServiceEventReceived",
        lambda event: events.append(event["backgroundServiceEvent"]["eventName"]),
    )
    devtools.send("BackgroundService.startObserving", {"service": "notifications"})
    devtools.send("BackgroundService.setRecording", {"service": "notifications", "shouldRecord": True})
    return lambda: poll_until(
        lambda: "Notification displayed" in events,
        within=WAIT_SECONDS,
        what="the shown notification",
        pause=serving(page),
    )


class RegisteredWorker(NamedTuple):
    """Skat's worker, registered by a signed-in person's page and active."""

    page: Page
    worker: Worker
    # Hands the worker a push as the browser's maker would.
    deliver: Callable[[str], None]
    wait_until_shown: Callable[[], object]


@pytest.fixture
def skat_worker(open_person: Callable[..., Page], e2e_server: RunningServer) -> RegisteredWorker:
    person = open_person(username="pia")
    person.context.grant_permissions(["notifications"], origin=e2e_server.base_url)
    person.goto(f"{e2e_server.base_url}/")
    devtools = person.context.new_cdp_session(person)
    wait_until_shown = shown_after(person, devtools)
    worker, deliver = registered_worker(person, devtools)
    return RegisteredWorker(person, worker, deliver, wait_until_shown)


def tap_calls(skat: RegisteredWorker) -> object:
    """Taps the shown notification and waits for what the worker then asks of the browser."""
    skat.worker.evaluate(TAP_THE_NOTIFICATION)
    return poll_until(
        lambda: skat.worker.evaluate("() => self.tapCalls"),
        within=WAIT_SECONDS,
        what="the tap",
        pause=serving(skat.page),
    )


def registered_worker(page: Page, devtools: CDPSession) -> tuple[Worker, Callable[[str], None]]:
    """Skat's worker, registered by the page and active, and a way to hand it a push."""
    registrations: dict[str, str] = {}
    devtools.on(
        "ServiceWorker.workerRegistrationUpdated",
        lambda event: registrations.update(
            {entry["scopeURL"]: entry["registrationId"] for entry in event["registrations"]}
        ),
    )
    devtools.send("ServiceWorker.enable")
    with page.context.expect_event("serviceworker") as started:
        page.evaluate(
            "async (path) => { await navigator.serviceWorker.register(path); await navigator.serviceWorker.ready; }",
            SERVICE_WORKER_PATH,
        )
    origin = page.evaluate("() => location.origin")
    registration_id = poll_until(
        lambda: registrations.get(f"{origin}/"),
        within=WAIT_SECONDS,
        what="the worker's registration",
        pause=serving(page),
    )

    def deliver(message: str) -> None:
        devtools.send(
            "ServiceWorker.deliverPushMessage",
            {"origin": origin, "registrationId": registration_id, "data": message},
        )

    return started.value, deliver


def confirming_push(page: Page, server: RunningServer, device: Device) -> Push:
    """Stores the device's subscription as the signed-in page would and takes the push Skat rang it with."""
    endpoint = f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}"
    status = page.evaluate(
        """async ([path, body]) => (await fetch(path, {
            method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(body)
        })).status""",
        [WEB_PUSH_SUBSCRIPTIONS_PATH, {"endpoint": endpoint, "keys": device.keys}],
    )
    assert status == 200
    return poll_until(
        lambda: next((push for push in server.push_service.pushes if push.url == endpoint), None),
        within=WAIT_SECONDS,
        what="the confirming push",
        pause=serving(page),
    )


def test_the_worker_shows_the_push_skat_sent_and_a_tap_goes_to_the_open_window(
    skat_worker: RegisteredWorker, e2e_server: RunningServer
) -> None:
    person = skat_worker.page
    device = Device()
    push = confirming_push(person, e2e_server, device)
    assert push.faults == ()
    skat_worker.worker.evaluate(RECORD_WAITED)

    skat_worker.deliver(json.dumps(device.reads(push)))

    skat_worker.wait_until_shown()
    shown = person.evaluate(SHOWN_NOTIFICATIONS)
    assert shown == [
        {
            "title": text(SOURCE_LANGUAGE, "app.name"),
            "body": text(SOURCE_LANGUAGE, "push.confirmation"),
            "tag": "",
            "data": {"navigate": e2e_server.base_url, "data": None},
        }
    ]

    # The open page is not yet the worker's own, as right after a first registration.
    assert person.evaluate("() => navigator.serviceWorker.controller") is None

    assert tap_calls(skat_worker) == [["focused", person.url]]
    assert person.evaluate(SHOWN_NOTIFICATIONS) == []
    assert skat_worker.worker.evaluate("() => self.waited") == ["push", "notificationclick"]


@pytest.mark.parametrize(
    ("navigate", "call", "address"),
    [
        pytest.param("{skat}/t/a", "opened", "{skat}/t/a", id="opens-an-address-no-window-is-at"),
        pytest.param("{skat}@elsewhere.example/t/a", "focused", "{skat}/", id="never-leaves-skat"),
        pytest.param(None, "focused", "{skat}/", id="without-an-address-goes-to-the-start-page"),
    ],
)
def test_the_worker_keeps_every_member_of_a_push_and_a_tap_goes_to_its_address_in_skat(
    skat_worker: RegisteredWorker, e2e_server: RunningServer, navigate: str | None, call: str, address: str
) -> None:
    navigate = navigate and navigate.format(skat=e2e_server.base_url)
    message = {"title": "Skat", "body": "Du bist dran.", "tag": "turn", "navigate": navigate, "data": {"table": "a"}}

    skat_worker.deliver(json.dumps({"web_push": 8030, "notification": message}))

    skat_worker.wait_until_shown()
    assert skat_worker.page.evaluate(SHOWN_NOTIFICATIONS) == [
        {
            "title": "Skat",
            "body": "Du bist dran.",
            "tag": "turn",
            "data": {"navigate": navigate, "data": {"table": "a"}},
        }
    ]
    assert tap_calls(skat_worker) == [[call, address.format(skat=e2e_server.base_url)]]


def test_a_new_worker_takes_over_at_once_and_answers_no_request(skat_worker: RegisteredWorker) -> None:
    assert skat_worker.worker.evaluate(INSTALL_AND_REQUEST) == {"tookOver": True, "answered": False}
