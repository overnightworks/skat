"""A call page around a Skat table, as hopin's page frames it, and Skat served on the site they share."""

import json
import struct
import time
import zlib
from contextlib import contextmanager
from functools import partial
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.web.constants import CALL_MODE, MODE_QUERY_NAME
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser_coverage import served_from
from tests.e2e.support.hands import read
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.looks import HOLES_CLOSED, TILE_BOXES, WATCH_THE_HOLES
from tests.e2e.support.server import FRAME_SITE, loopback_sign_in, running_skat
from tests.e2e.support.tables import chairs_of, open_new_table

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator
    from pathlib import Path

    from playwright.sync_api import Frame, FrameLocator, Page

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.server import RunningServer
    from tests.e2e.support.waited_clock import WaitedClock

# One site, as hopin and Skat share one in production: a frame of another site gets no session cookie.
SKAT_HOST = f"skat.{FRAME_SITE}"
CALL_HOST = f"call.{FRAME_SITE}"
OTHER_HOST = f"other.{FRAME_SITE}"
# Nothing listens on either port: the page routes answer the call host.
CALL_PORT = 8444
OTHER_PORT = CALL_PORT + 1
CALL_ORIGIN = f"https://{CALL_HOST}:{CALL_PORT}"
OTHER_ORIGIN = f"https://{OTHER_HOST}:{OTHER_PORT}"
HTTP_OK = 200
# Chromium's console line for a frame its content security policy refused.
FRAME_REFUSED = "frame-ancestors"
# The attributes hopin's call page puts on the frame that holds a Skat table.
CALL_FRAME_ATTRIBUTES = (
    'sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox" '
    'allow="" referrerpolicy="no-referrer"'
)
FRAME = "#stage"
THREE_CHAIRS = 3
TWO_FRAMES = "() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
# Keeps on window.markers the marker a sender posts behind its message, which tells that the message has arrived.
HEARD_MARKERS = """() => {
    window.markers = [];
    addEventListener("message", (event) => { if (event.data?.marker !== undefined) markers.push(event.data.marker); });
}"""
VALID_HELLO = {"v": 1, "type": "hello", "attachment": 1, "attempt": None}
MEGABYTE = 1_000_000
# Who sends what that the frame must not take for the call's greeting.
BAD_MESSAGES = [
    pytest.param("a sibling on another origin", VALID_HELLO, id="sibling-on-another-origin"),
    pytest.param("a sibling on the call origin", VALID_HELLO, id="sibling-on-the-call-origin"),
    pytest.param("the call", "hello", id="a-string"),
    pytest.param("the call", {**VALID_HELLO, "extra": "x" * MEGABYTE}, id="a-megabyte-field"),
    pytest.param("the call", {**VALID_HELLO, "v": 2}, id="version-2"),
]


def serve_on_the_frame_site(
    e2e_server: RunningServer,
    directory: Path,
    *,
    clock: WaitedClock | None = None,
    **overrides: str | None,
) -> Iterator[RunningServer]:
    """A second server on `e2e_server`'s database for the frame's site, whose waits follow `clock` when one is given."""
    loopback = loopback_sign_in(directory, SKAT_HOST, **overrides)
    tls = directory / "tls"
    tls.mkdir()
    with running_skat(
        loopback,
        tls,
        e2e_server.engine,
        chair_clock=clock or time.monotonic,
        now=None if clock is None else clock.moment,
    ) as server:
        yield server


def table_url(server: RunningServer, path: str) -> str:
    return f"{server.base_url}{path}?{MODE_QUERY_NAME}={CALL_MODE}"


def page_holding(frame_address: str, style: str = "") -> str:
    return (
        f'<!doctype html><title>call</title><iframe id="stage" src="{frame_address}" style="{style}" '
        f"{CALL_FRAME_ATTRIBUTES}></iframe>"
    )


# The greeting call page's script: it records what the Skat frame posts, greets a `ready` when asked, and lets a test
# send one message to the frame (`sendToStage`), the valid greeting (`greet`) or a `placed` for keys (`place`) itself.
# Like the call, it draws a stand-in video at the sent box of every placed key, under the transparent frame, and
# answers every `seats` with a `placed` of all its keys when `placeEverySeats` is set.
_GREETING_SCRIPT = """
window.messages = [];
window.greetEveryReady = GREET_EVERY_READY;
window.placeEverySeats = false;
window.placedKeys = [];
let tableId = null;
const stage = () => document.getElementById("stage").contentWindow;
window.sendToStage = (data) => stage().postMessage(data, SKAT_ORIGIN);
window.greet = () => sendToStage({ v: 1, type: "hello", attachment: 1, attempt: null });
window.lastSeats = () => messages.findLast((message) => message?.type === "seats") ?? null;
const redraw = () => {
    document.querySelectorAll(".stand-in").forEach((video) => video.remove());
    for (const seat of lastSeats()?.seats ?? []) {
        if (!placedKeys.includes(seat.key)) continue;
        const video = document.createElement("div");
        const { x, y, w, h } = seat.box;
        const { tl, tr, br, bl } = seat.radius ?? {};
        video.className = "stand-in";
        video.dataset.key = seat.key;
        const radius = seat.shape === "round" ? "50%" : `${tl}px ${tr}px ${br}px ${bl}px`;
        video.style.cssText = `position:fixed;z-index:0;background:rgb(255,0,255);left:${x}px;top:${y}px;`
            + `width:${w}px;height:${h}px;border-radius:${radius}`;
        document.body.append(video);
    }
};
window.place = (keys) => {
    placedKeys = keys;
    redraw();
    sendToStage({ v: 1, type: "placed", table: tableId, keys });
};
addEventListener("message", (event) => {
    if (event.source !== stage() || event.origin !== SKAT_ORIGIN) return;
    messages.push(event.data);
    if (event.data?.type === "ready") {
        tableId = event.data.table;
        if (greetEveryReady) greet();
    } else if (event.data?.type === "seats") {
        if (placeEverySeats) place(event.data.seats.map((seat) => seat.key));
        else redraw();
    }
});
"""

# Behind the transparent frame: a colour no part of the table has, so a pixel shows what lies under it.
BEHIND_THE_FRAME = "rgb(0, 200, 0)"
BEHIND_THE_FRAME_PIXEL = (0, 200, 0)
STAND_IN = (255, 0, 255)
# What the page lays over the call (a panel's shadow, a glow, a mark) shades a pixel by far less than the table's own
# colours differ from the two the call shows.
SHADE_TOLERANCE = 48
_CALL_PAGE_STYLE = f"<style>html {{ color-scheme: dark; background: {BEHIND_THE_FRAME}; }}</style>"
FRAME_FILLING_THE_SCREEN = "position:fixed;inset:0;width:100%;height:100%;border:0;z-index:1;color-scheme:dark"
# The boxes hopin's stage gives a Skat table under its 116 px top, on a desktop and on a phone.
HOPIN_FRAME_SIZES = {"1264x540": (1264, 540), "374x564": (374, 564)}


def frame_of_size(width: int, height: int) -> str:
    return (
        f"position:fixed;left:8px;top:116px;width:{width}px;height:{height}px;border:0;border-radius:16px;"
        "z-index:1;color-scheme:dark"
    )


def greeting_page_holding(
    frame_address: str,
    skat_origin: str,
    *,
    greets_every_ready: bool = False,
    filling_the_screen: bool = False,
    frame_style: str | None = None,
) -> str:
    """The call page of `page_holding`, recording the frame's messages and greeting as the call page does."""
    script = _GREETING_SCRIPT.replace("SKAT_ORIGIN", json.dumps(skat_origin)).replace(
        "GREET_EVERY_READY", json.dumps(greets_every_ready)
    )
    style = frame_style or (FRAME_FILLING_THE_SCREEN if filling_the_screen else "")
    # A phone lays a page without this out 980 px wide, as the call's own page never does.
    viewport = '<meta name="viewport" content="width=device-width, initial-scale=1">'
    return viewport + page_holding(frame_address, style) + _CALL_PAGE_STYLE + f"<script>{script}</script>"


def add_sibling(visitor: Page, name: str, attributes: str) -> Frame:
    visitor.evaluate(
        """([name, attributes]) => new Promise((resolve) => {
            document.body.insertAdjacentHTML("beforeend", `<iframe name="${name}" ${attributes}></iframe>`);
            document.querySelector(`iframe[name="${name}"]`).addEventListener("load", resolve);
        })""",
        [name, attributes],
    )
    frame = visitor.frame(name=name)
    assert frame is not None
    return frame


def sender_from_a_sibling(sibling: Frame) -> Callable[[Any, int], None]:
    return lambda data, marker: sibling.evaluate(
        """([data, marker]) => {
            const stage = parent.frames[0];
            stage.postMessage(data, "*");
            stage.postMessage({ marker }, "*");
        }""",
        [data, marker],
    )


def pixel_at(page: Page, x: float, y: float) -> tuple[int, int, int]:
    """The colour on screen at a point of the page, read from a one-pixel screenshot (an unfiltered 8-bit PNG)."""
    png = page.screenshot(clip={"x": x, "y": y, "width": 1, "height": 1})
    data = b"".join(_png_chunks(png, b"IDAT"))
    channels = 4 if png[25] == PNG_RGBA else 3
    raw = zlib.decompress(data)
    # One row of one pixel: whatever its filter, the first pixel's bytes are the colour.
    red, green, blue = raw[1], raw[2], raw[3]
    assert len(raw) == 1 + channels
    return red, green, blue


PNG_RGBA = 6


def _near(pixel: tuple[int, int, int], colour: tuple[int, int, int]) -> bool:
    return all(abs(seen - shown) <= SHADE_TOLERANCE for seen, shown in zip(pixel, colour, strict=True))


def is_the_stand_in(pixel: tuple[int, int, int]) -> bool:
    """The pixel shows the call's stand-in video, maybe shaded by what the page lays over it."""
    return _near(pixel, STAND_IN)


def is_the_call(pixel: tuple[int, int, int]) -> bool:
    """The pixel shows the call, the stand-in video or what lies behind the frame, and not the table."""
    return is_the_stand_in(pixel) or _near(pixel, BEHIND_THE_FRAME_PIXEL)


def _png_chunks(png: bytes, kind: bytes) -> Iterator[bytes]:
    position = len(PNG_SIGNATURE)
    while position < len(png):
        (length,) = struct.unpack(">I", png[position : position + 4])
        if png[position + 4 : position + 8] == kind:
            yield png[position + 8 : position + 8 + length]
        position += 12 + length


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def new_table(open_person: Callable[..., Page], server: RunningServer) -> str:
    return open_new_table(open_person(server=server), server)


occupied_tile_boxes: Callable[[FrameLocator], list[dict[str, float]]] = partial(read, reader=TILE_BOXES)
watch_the_holes: Callable[[FrameLocator], None] = partial(read, reader=WATCH_THE_HOLES)
holes_closed: Callable[[FrameLocator], list[int]] = partial(read, reader=HOLES_CLOSED)


def assert_page_fits_its_width(scope: Page | FrameLocator) -> None:
    """The page, or the page in a frame, has nothing to scroll sideways."""
    assert scope.locator("html").evaluate("page => page.scrollWidth <= page.clientWidth")


def assert_page_fits_its_frame(scope: Page | FrameLocator) -> None:
    """The page, or the page in a frame, has nothing to scroll in either direction."""
    assert_page_fits_its_width(scope)
    assert scope.locator("html").evaluate("page => page.scrollHeight <= innerHeight")


def call_label(name: str) -> str:
    return kit_text("agent.callLabel", name=name)


def sits_note(name: str) -> str:
    return text(SOURCE_LANGUAGE, "table.agentSits", name=name)


RECORDED_READIES = 'window.messages.filter((message) => message?.type === "ready").length'
RECORDED_SEATS = 'window.messages.filter((message) => message?.type === "seats").length'


@contextmanager
def in_the_greeting_call(
    visitor: Page,
    browser_coverage: BrowserCoverage,
    server: RunningServer,
    address: str,
    *,
    greets: bool = False,
    filling_the_screen: bool = False,
) -> Generator[Frame]:
    page = greeting_page_holding(
        address, server.base_url, greets_every_ready=greets, filling_the_screen=filling_the_screen
    )
    with served_from(CALL_ORIGIN, visitor, browser_coverage, page):
        visitor.goto(f"{CALL_ORIGIN}/")
        handle = visitor.locator(FRAME).element_handle()
        frame = handle.content_frame()
        assert frame is not None
        yield frame


def messages_of_the_frame(visitor: Page) -> list[Any]:
    return visitor.evaluate("window.messages")


def wait_for_ready(visitor: Page, readies: int = 1) -> None:
    visitor.wait_for_function(f"{RECORDED_READIES} >= {readies}")


def wait_for_seats(visitor: Page, posts: int = 1) -> None:
    visitor.wait_for_function(f"{RECORDED_SEATS} >= {posts}")


def place_all(visitor: Page) -> list[str]:
    """The call places every key of the latest seats and draws its stand-ins."""
    keys = [seat["key"] for seat in visitor.evaluate("lastSeats()")["seats"]]
    visitor.evaluate("keys => place(keys)", keys)
    return keys


def sender_from_the_call(visitor: Page) -> Callable[[Any, int], None]:
    return lambda data, marker: visitor.evaluate(
        "([data, marker]) => { sendToStage(data); sendToStage({ marker }); }", [data, marker]
    )


@contextmanager
def in_a_call_that_sent_a_bad_message(
    visitor: Page,
    browser_coverage: BrowserCoverage,
    server: RunningServer,
    path: str,
    sender: str,
    data: Any,
) -> Generator[None]:
    """A call around the table at `path`, not yet greeting it, whose frame has heard `data` from `sender`, a case
    of `BAD_MESSAGES`.
    """
    with (
        in_the_greeting_call(visitor, browser_coverage, server, table_url(server, path)) as skat,
        served_from(OTHER_ORIGIN, visitor, browser_coverage, "<!doctype html><title>other</title>"),
    ):
        wait_for_ready(visitor)
        expect(chairs_of(visitor.frame_locator(FRAME))).to_have_count(THREE_CHAIRS)
        skat.evaluate(HEARD_MARKERS)
        if sender == "the call":
            send = sender_from_the_call(visitor)
        elif sender == "a sibling on another origin":
            send = sender_from_a_sibling(add_sibling(visitor, "other", f'src="{OTHER_ORIGIN}/"'))
        else:
            send = sender_from_a_sibling(add_sibling(visitor, "same", 'srcdoc=""'))
        send(data, 1)
        skat.wait_for_function("marker => markers.includes(marker)", arg=1)
        yield
