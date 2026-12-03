import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

POLL_SECONDS = 0.1


def first_within[Found](
    condition: Callable[[], Found | None],
    *,
    within: float,
    pause: Callable[[float], object] = time.sleep,
    every: float = POLL_SECONDS,
) -> Found | None:
    """The condition's first truthy value, asked at least once and then every `every` seconds, or None once `within`
    seconds have passed. `pause` waits between two asks: a Playwright page serves its routes only while its own thread
    waits, so a poll of a page passes the page's wait.
    """
    deadline = time.monotonic() + within
    while True:
        found = condition()
        if found:
            return found
        if time.monotonic() >= deadline:
            return None
        pause(every)


def poll_until[Found](
    condition: Callable[[], Found | None],
    *,
    within: float,
    what: str,
    pause: Callable[[float], object] = time.sleep,
    every: float = POLL_SECONDS,
) -> Found:
    """The condition's first truthy value; the test fails with `what` when it stays falsy for `within` seconds."""
    found = first_within(condition, within=within, pause=pause, every=every)
    if not found:
        raise AssertionError(f"{what} did not come in time")
    return found
