"""The table's menu: every table matter that is not the game's next decision lies behind its key."""

from typing import TYPE_CHECKING

from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.hands import read
from tests.e2e.support.looks import AGENTS_PANEL, Family, Look, look_of, on_its_look, record_look

if TYPE_CHECKING:
    from playwright.sync_api import FrameLocator, Locator

MENU_KEY = old_surface.MENU_KEY
MENU = old_surface.TABLE_MENU
GIVE_UP_ROW = old_surface.GIVE_UP_ROW
SHORTEN_ROW = old_surface.SHORTEN_ROW
PLAY_OPEN_ROW = old_surface.PLAY_OPEN_ROW
AGENTS = text(SOURCE_LANGUAGE, "table.agents")
# The open agents' list keeps this far from either edge of the viewport, in pixels.
EDGE_MARGIN = 16
ACCOUNT = text(SOURCE_LANGUAGE, "account.title")
ACCOUNT_PANEL = old_surface.ACCOUNT_PANEL
STYLE_KEY = text(SOURCE_LANGUAGE, "table.style")
NEW_LOOK = text(SOURCE_LANGUAGE, "table.newLook")
# A point of today's page that lies outside the menu and on nothing that takes a tap.
TODAY_BESIDE_THE_MENU = (4, 4)


def menu_key(person: Page | FrameLocator) -> Locator:
    """The key that opens the table's menu."""
    return on_its_look(person, Family.SEATS, {Look.TODAY: old_surface.menu_key, Look.LAMPE: lampe.menu_key})(person)


def open_table_menu(person: Page | FrameLocator) -> Locator:
    """The table's menu with its key tapped open; an open one stays open."""
    menu = on_its_look(person, Family.SEATS, {Look.TODAY: old_surface.table_menu, Look.LAMPE: lampe.table_menu})(person)
    if not menu.is_visible():
        menu_key(person).click()
    expect(menu).to_be_visible()
    return menu


def menu_panel(person: Page | FrameLocator) -> Locator:
    """The table's menu, open or not."""
    return on_its_look(person, Family.FRAME, {Look.TODAY: old_surface.table_menu, Look.LAMPE: lampe.table_menu})(person)


def close_table_menu(person: Page) -> None:
    """The table's menu closed by Escape, the way a person dismisses it."""
    person.keyboard.press("Escape")
    expect(menu_panel(person)).to_be_hidden()


def _tap_the_corner_of_today(person: Page) -> None:
    person.mouse.click(*TODAY_BESIDE_THE_MENU)


def _tap_the_watchers_count(person: Page) -> None:
    lampe.watchers(person).click()


def tap_beside_the_menu(person: Page) -> None:
    """A tap outside the menu that lands on nothing which takes a tap, as a person's tap beside an open panel."""
    on_its_look(person, Family.FRAME, {Look.TODAY: _tap_the_corner_of_today, Look.LAMPE: _tap_the_watchers_count})(
        person
    )


def menu_button(person: Page | FrameLocator, name: str) -> Locator:
    """The menu's button of this exact name, with the menu opened first."""
    return open_table_menu(person).get_by_role("button", name=name, exact=True)


def switch_the_look(person: Page, look: Look) -> None:
    """The person flips „Neuer Look (im Bau)“ in the menu of the surface she is on, which shows `look` from then on."""
    if look_of(person) is Look.TODAY:
        menu_button(person, STYLE_KEY).click()
    else:
        open_table_menu(person)
    person.get_by_role("switch", name=NEW_LOOK).click()
    record_look(person.context, look)


def agents_panel(person: Page | FrameLocator) -> Locator:
    """The panel of the agents the viewer may call or send away, which each look draws as a panel of its own."""
    return read(person, reader=AGENTS_PANEL)


def open_agents_panel(person: Page | FrameLocator) -> Locator:
    """The panel of the agents, opened by the menu's „Agenten“ row; an open one stays open."""
    panel = agents_panel(person)
    if not panel.is_visible():
        menu_button(person, AGENTS).click()
    expect(panel).to_be_visible()
    return panel


def open_account_panel(person: Page | FrameLocator) -> Locator:
    """The panel of the account with the legal links, opened by the menu's account row."""
    menu_button(person, ACCOUNT).click()
    panel = on_its_look(person, Family.FRAME, {Look.TODAY: old_surface.account_panel, Look.LAMPE: lampe.account_panel})(
        person
    )
    expect(panel).to_be_visible()
    return panel


def menu_row(person: Page | FrameLocator, row: str) -> Locator:
    """The menu's row of this selector, with the menu opened first."""
    return open_table_menu(person).locator(row)
