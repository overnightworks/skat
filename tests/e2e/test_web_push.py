"""A browser's full build shows the push Skat sends a device, through Skat's service worker: the store route, the
encrypted push, the worker and the notification are real, and only the browser's line to its maker is stood in for.
"""

import json
import os
import secrets
from typing import TYPE_CHECKING

import pytest

from skat.web.constants import SERVICE_WORKER_PATH
from skat.web.web_push import WEB_PUSH_SUBSCRIPTIONS_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import serving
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
    return shown.map(({ title, body, data }) => ({ title, body, address: data.navigate }));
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
def browser(launch_browser: Callable[..., Browser]) -> Iterator[Browser]:
    """The full Chromium, for the headless shell shows no notification. It reaches no session bus, so a test's
    notification pops up on no desktop.
    """
    full = launch_browser(channel="chromium", env={**os.environ, "DBUS_SESSION_BUS_ADDRESS": "disabled:"})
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


def registered_worker(page: Page, devtools: CDPSession) -> tuple[Worker, Callable[[str], None]]:
    """Skat's worker, registered by the page and active, and a way to hand it a push as the browser's maker would."""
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
    open_person: Callable[..., Page], e2e_server: RunningServer
) -> None:
    person = open_person(username="pia")
    person.context.grant_permissions(["notifications"], origin=e2e_server.base_url)
    person.goto(f"{e2e_server.base_url}/")
    devtools = person.context.new_cdp_session(person)
    wait_until_shown = shown_after(person, devtools)
    worker, deliver = registered_worker(person, devtools)
    device = Device()
    push = confirming_push(person, e2e_server, device)
    assert push.faults == ()

    deliver(json.dumps(device.reads(push)))

    wait_until_shown()
    shown = person.evaluate(SHOWN_NOTIFICATIONS)
    assert shown == [
        {
            "title": text(SOURCE_LANGUAGE, "app.name"),
            "body": text(SOURCE_LANGUAGE, "push.confirmation"),
            "address": e2e_server.base_url,
        }
    ]

    # The open page is not yet the worker's own, as right after a first registration.
    assert person.evaluate("() => navigator.serviceWorker.controller") is None
    worker.evaluate(TAP_THE_NOTIFICATION)

    calls = poll_until(
        lambda: worker.evaluate("() => self.tapCalls"), within=WAIT_SECONDS, what="the tap", pause=serving(person)
    )
    assert calls == [["focused", person.url]]
    assert person.evaluate(SHOWN_NOTIFICATIONS) == []
