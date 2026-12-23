"""The switch „Neuer Look (im Bau)“ shows the look under construction on the device that turned it on, only there."""

from functools import partial
from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import Page, expect
from webauth.ports import AccountTheme

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.lampe import account_panel, room, table_menu
from tests.e2e.support.looks import Look
from tests.e2e.support.people import DESKTOP, LOW_PHONE, SMALL_PHONE
from tests.e2e.support.style import STYLES, give_the_table_its_style
from tests.e2e.support.table_menu import (
    NEW_LOOK,
    STYLE_KEY,
    menu_button,
    open_account_panel,
    open_table_menu,
    switch_the_look,
)
from tests.e2e.support.tables import open_new_table, watch
from tests.support.signed_in import signed_in_member

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

TABLE = text(SOURCE_LANGUAGE, "table.landmark")
MENU = text(SOURCE_LANGUAGE, "table.menu")
COPY_LINK = text(SOURCE_LANGUAGE, "table.copyLink")
RULES = text(SOURCE_LANGUAGE, "rules.title")
STAND_UP = text(SOURCE_LANGUAGE, "table.standUp")
ACCOUNT = text(SOURCE_LANGUAGE, "account.title")
LOBBY = text(SOURCE_LANGUAGE, "table.lobby")


@pytest.mark.parametrize("style", STYLES)
def test_a_seated_person_turns_the_new_look_on_for_this_device_alone_and_the_switch_on_it_brings_todays_surface_back(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], style: str
) -> None:
    on_todays_surface = partial(open_person, look=Look.TODAY, **DESKTOP)
    anna = record_page_errors(on_todays_surface(username="anna"), page_errors)
    path = open_new_table(anna, e2e_server)
    ben = record_page_errors(on_todays_surface(username="ben"), page_errors)
    watch(ben, e2e_server, path)
    give_the_table_its_style(anna, (anna, ben), style)
    new_surface = anna.get_by_role("main", name=TABLE)
    expect(new_surface).to_have_count(0)

    switch_the_look(anna, Look.LAMPE)

    expect(new_surface).to_be_visible()
    new_surface.get_by_role("button", name=MENU).click()
    expect(anna.get_by_role("switch", name=NEW_LOOK)).to_be_checked()
    expect(ben.get_by_role("main")).to_be_visible()
    expect(ben.get_by_role("main", name=TABLE)).to_have_count(0)

    anna.reload()

    expect(new_surface).to_be_visible()
    new_surface.get_by_role("button", name=MENU).click()
    expect(anna.get_by_role("switch", name=NEW_LOOK)).to_be_checked()

    switch_the_look(anna, Look.TODAY)

    expect(new_surface).to_have_count(0)
    expect(anna.get_by_role("main")).to_be_visible()
    menu_button(anna, STYLE_KEY).click()
    expect(anna.get_by_role("switch", name=NEW_LOOK)).not_to_be_checked()


def open_the_new_looks_table(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> tuple[Page, str]:
    """A person's page on a table shown in the new look, with the table's path."""
    anna = record_page_errors(open_person(look=Look.LAMPE, username="anna", **DESKTOP), page_errors)
    return anna, open_new_table(anna, e2e_server)


def test_a_persons_choice_of_light_or_dark_reaches_the_page_and_leaves_the_new_looks_colours_alike(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    _, path = open_the_new_looks_table(open_person, e2e_server, page_errors)
    colours = {}
    for choice in AccountTheme:
        member = signed_in_member(e2e_server.stores, e2e_server.config, account_theme=choice)
        person = record_page_errors(open_person(signed_in=False, look=Look.LAMPE, **DESKTOP), page_errors)
        person.context.add_cookies(member.session.browser_cookies(e2e_server.host))
        watch(person, e2e_server, path)
        expect(person.locator("html")).to_have_attribute("data-theme", choice)

        colours[choice] = room(person).evaluate(
            "room => [getComputedStyle(room).colorScheme, getComputedStyle(room).getPropertyValue('--fail')]"
        )

    assert colours[AccountTheme.LIGHT] == colours[AccountTheme.DARK]


def test_the_new_looks_menu_closes_on_escape(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    anna, _ = open_the_new_looks_table(open_person, e2e_server, page_errors)
    new_look = anna.get_by_role("switch", name=NEW_LOOK)

    anna.get_by_role("main", name=TABLE).get_by_role("button", name=MENU).click()

    expect(new_look).to_be_visible()

    anna.keyboard.press("Escape")

    expect(new_look).to_have_count(0)


def test_the_new_looks_link_row_copies_the_absolute_link_of_the_table_and_closes_the_menu(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    anna, path = open_the_new_looks_table(open_person, e2e_server, page_errors)
    anna.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=e2e_server.base_url)

    menu_button(anna, COPY_LINK).click()

    expect(table_menu(anna)).to_be_hidden()
    assert anna.evaluate("navigator.clipboard.readText()") == f"{e2e_server.base_url}{path}"


def test_the_new_looks_rules_row_opens_the_rules_sheet_and_escape_hands_the_focus_back_to_the_menu(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    anna, _ = open_the_new_looks_table(open_person, e2e_server, page_errors)

    menu_button(anna, RULES).click()

    expect(anna.get_by_role("dialog", name=RULES, exact=True)).to_be_visible()
    expect(table_menu(anna)).to_be_hidden()

    anna.keyboard.press("Escape")

    expect(anna.get_by_role("dialog", name=RULES, exact=True)).to_be_hidden()
    expect(anna.get_by_role("button", name=MENU)).to_be_focused()


def test_the_new_looks_account_panel_closes_on_escape(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    anna, _ = open_the_new_looks_table(open_person, e2e_server, page_errors)
    panel = open_account_panel(anna)

    anna.keyboard.press("Escape")

    expect(panel).to_be_hidden()


def test_every_row_of_the_new_looks_menu_can_be_reached_on_a_very_short_screen_with_the_lobby_key_in_view(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str]
) -> None:
    anna = record_page_errors(open_person(look=Look.LAMPE, username="anna", **SMALL_PHONE), page_errors)
    open_new_table(anna, e2e_server)
    anna.set_viewport_size(LOW_PHONE["viewport"])
    menu = open_table_menu(anna)

    expect(menu).to_be_in_viewport(ratio=1)
    assert menu.evaluate("panel => panel.scrollHeight > panel.clientHeight")
    for name in (STAND_UP, ACCOUNT):
        row = menu.get_by_role("button", name=name)
        row.scroll_into_view_if_needed()
        expect(row).to_be_in_viewport(ratio=1)
    expect(anna.get_by_role("link", name=LOBBY)).to_be_in_viewport()
    menu.get_by_role("button", name=ACCOUNT).click()
    expect(account_panel(anna)).to_be_visible()
