from dataclasses import replace
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.store.tables import PostgresTableTransactions
from skat.table.look_ids import DEFAULT_TABLE_STYLE, StyleId
from skat.web.style import TABLE_STYLE_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.audio import (
    sea_levels,
    sea_starts,
    tap,
    wait_for_the_sea_to_fall_silent,
    wait_for_the_sea_to_start,
)
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.passed_in_series import refuse
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.style import built_styles, choose_style, chosen_style, expect_the_style
from tests.e2e.support.table_menu import STYLE_KEY, menu_button, open_table_menu

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

SOUND_PANEL = text(SOURCE_LANGUAGE, "sound.panelName")
TONE = text(SOURCE_LANGUAGE, "sound.tone")
COMMAND_FAILED = text(SOURCE_LANGUAGE, "table.commandFailed")
# A well-formed style id that no look of the build announces.
UNANNOUNCED_STYLE = StyleId("no-look-announces-this")


def test_a_table_has_the_default_style_until_a_seated_person_changes_it(table: PlayingTable) -> None:
    for person in table.everyone:
        expect_the_style(person, DEFAULT_TABLE_STYLE)


def test_a_stored_style_no_look_announces_is_drawn_in_the_default_look_and_a_chosen_style_takes(
    table: PlayingTable,
) -> None:
    stored = table.declaring.stored()
    with PostgresTableTransactions(table.declaring.server.engine).begin() as transaction:
        transaction.save_table(replace(stored, style=UNANNOUNCED_STYLE, version=stored.version + 1), played_at=None)
    for person in table.everyone:
        person.reload()
        expect_the_style(person, DEFAULT_TABLE_STYLE)

    choose_style(table.pages[table.seat_at["forehand"]], chosen_style())

    for person in table.everyone:
        expect_the_style(person, chosen_style())


def test_a_seated_person_changes_the_style_for_every_page_at_the_table_and_it_stays_after_a_reload(
    table: PlayingTable,
) -> None:
    chooser = table.pages[table.seat_at["forehand"]]

    choose_style(chooser, chosen_style())

    for person in table.everyone:
        expect_the_style(person, chosen_style())
    table.watcher.reload()
    expect_the_style(table.watcher, chosen_style())

    choose_style(table.pages[table.seat_at["rearhand"]], DEFAULT_TABLE_STYLE)

    for person in table.everyone:
        expect_the_style(person, DEFAULT_TABLE_STYLE)


def test_a_watcher_has_no_key_for_the_style(table: PlayingTable) -> None:
    expect(open_table_menu(table.watcher).get_by_role("button", name=STYLE_KEY, exact=True)).to_have_count(0)
    expect(menu_button(table.pages[table.seat_at["forehand"]], STYLE_KEY)).to_be_visible()


def test_the_sea_runs_under_the_tables_style_after_a_tap_and_follows_the_mute(table: PlayingTable) -> None:
    watcher = table.watcher
    choose_style(table.pages[table.seat_at["forehand"]], chosen_style())
    expect_the_style(watcher, chosen_style())
    assert sea_starts(watcher) == 0

    tap(watcher)

    wait_for_the_sea_to_start(watcher)
    assert sea_levels(watcher)[-1] > 0
    watcher.get_by_role("button", name=SOUND_PANEL).click()
    watcher.get_by_role("switch", name=TONE).set_checked(False)
    wait_for_the_sea_to_fall_silent(watcher)

    choose_style(table.pages[table.seat_at["forehand"]], DEFAULT_TABLE_STYLE)
    expect_the_style(watcher, DEFAULT_TABLE_STYLE)
    assert sea_levels(watcher)[-1] == 0


def test_a_refused_style_shows_the_failure_and_leaves_the_tables_style_marked(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    # The browser logs the refused choice as a console error; that refusal is the point of this test.
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, console=False)
    chooser = table.pages[table.seat_at["forehand"]]

    chooser.route(f"**{table.declaring.api_path}{TABLE_STYLE_SUFFIX}", refuse)
    menu_button(chooser, STYLE_KEY).click()
    old_surface.style_tile(chooser, chosen_style()).click()

    expect(chooser.get_by_role("status").filter(has_text=COMMAND_FAILED)).to_be_visible()
    expect(old_surface.style_tile(chooser, DEFAULT_TABLE_STYLE).get_by_role("radio")).to_be_checked()
    expect_the_style(chooser, DEFAULT_TABLE_STYLE)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_style_panel_offers_every_style_and_changes_the_table_at_every_width(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, form_factor, game="kreuz")
    chooser = table.pages[table.seat_at["forehand"]]

    menu_button(chooser, STYLE_KEY).click()

    styles = chooser.get_by_role("radiogroup", name=STYLE_KEY, exact=True).get_by_role("radio")
    expect(styles).to_have_count(len(built_styles()))
    old_surface.style_tile(chooser, chosen_style()).click()
    for person in table.everyone:
        expect_the_style(person, chosen_style())
    chooser.keyboard.press("Escape")
    expect(menu_button(chooser, STYLE_KEY)).to_be_visible()
    assert page_errors == []
