import struct
from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import expect

from skat.web.constants import MANIFEST_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import request_from_server

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

APP_NAME = text(SOURCE_LANGUAGE, "app.name")
YOUR_TURN = text(SOURCE_LANGUAGE, "lobby.chipYourTurn")
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
# What Chromium requires of an installable app's icons.
REQUIRED_ICON_SIZES = {192, 512}
# The display modes Chromium accepts for an installable app.
INSTALLABLE_DISPLAY_MODES = {"standalone", "minimal-ui", "fullscreen"}


def png_size(image: bytes) -> int:
    assert image.startswith(PNG_SIGNATURE)
    width, height = struct.unpack(">II", image[16:24])
    assert width == height
    return width


def test_the_title_says_whose_turn_it_is_and_returns_to_the_app_name(table: PlayingTable) -> None:
    second = table.pages[table.seat_at["middlehand"]]
    expect(second).to_have_title(APP_NAME)

    table.play_through_the_api(table.own_cards(table.seat_at["forehand"])[0])
    expect(second).to_have_title(YOUR_TURN)

    table.play_through_the_api(sorted(table.legal_cards(table.seat_at["middlehand"]))[0])
    expect(second).to_have_title(APP_NAME)


def test_the_page_links_a_manifest_whose_icons_are_served(
    open_person: Callable[..., Page], e2e_server: RunningServer
) -> None:
    person = open_person(username="anna")
    person.goto(f"{e2e_server.base_url}/")
    link = person.locator('link[rel="manifest"]')
    expect(link).to_have_attribute("href", MANIFEST_PATH)
    expect(link).to_have_attribute("crossorigin", "use-credentials")

    response = request_from_server(person, f"{e2e_server.base_url}{MANIFEST_PATH}")

    assert response.ok
    assert response.headers["content-type"] == "application/manifest+json"
    manifest = response.json()
    assert manifest["name"] == APP_NAME
    assert manifest["display"] in INSTALLABLE_DISPLAY_MODES
    assert request_from_server(person, f"{e2e_server.base_url}{manifest['start_url']}").ok
    sizes = set()
    for icon in manifest["icons"]:
        image = request_from_server(person, f"{e2e_server.base_url}{icon['src']}")
        assert image.ok
        assert image.headers["content-type"] == icon["type"]
        size = png_size(image.body())
        assert icon["sizes"] == f"{size}x{size}"
        sizes.add(size)
    assert sizes >= REQUIRED_ICON_SIZES
