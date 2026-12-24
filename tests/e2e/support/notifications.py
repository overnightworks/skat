"""The browser an end-to-end test shows notifications in: the full Chromium, what it has shown, and a push handed to
Skat's worker the way the browser's maker would, whose own line is the one thing stood in for.
"""

import os
from typing import TYPE_CHECKING, Any

import pytest

from tests.e2e.support.browser import serving
from tests.e2e.support.server import LOOPBACK_HOST
from tests.support.polling import poll_until

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from playwright.sync_api import Browser, CDPSession, Page

WAIT_SECONDS = 10
SHOWN_NOTIFICATIONS = """async () => {
    const registration = await navigator.serviceWorker.ready;
    const shown = await registration.getNotifications();
    return shown.map(({ title, body, tag, data }) => ({ title, body, tag, data }));
}"""


@pytest.fixture(scope="module")
def browser(launch_browser: Callable[..., Browser], browser_type_launch_args: dict[str, Any]) -> Iterator[Browser]:
    """The full Chromium, for the headless shell shows no notification: a module that imports this runs its pages in
    it. It reaches no session bus, so a test's notification pops up on no desktop, and it finds no host but loopback,
    for its own background services would otherwise call their maker.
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


def push_delivery(page: Page, devtools: CDPSession) -> Callable[[str], None]:
    """A way to hand a push to the worker of the page's origin; call it before the worker is registered or after."""
    registrations: dict[str, str] = {}
    devtools.on(
        "ServiceWorker.workerRegistrationUpdated",
        lambda event: registrations.update(
            {entry["scopeURL"]: entry["registrationId"] for entry in event["registrations"]}
        ),
    )
    devtools.send("ServiceWorker.enable")

    def deliver(message: str) -> None:
        origin = page.evaluate("() => location.origin")
        registration_id = poll_until(
            lambda: registrations.get(f"{origin}/"),
            within=WAIT_SECONDS,
            what="the worker's registration",
            pause=serving(page),
        )
        devtools.send(
            "ServiceWorker.deliverPushMessage",
            {"origin": origin, "registrationId": registration_id, "data": message},
        )

    return deliver
