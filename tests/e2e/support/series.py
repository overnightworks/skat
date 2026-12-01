"""The readers of the series on the table page: its game count, the list of games, a game's sheet and the standings."""

from typing import TYPE_CHECKING

from tests.e2e.support import old_surface
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

    from tests.e2e.support.looks import Scope


def series_count(person: Scope) -> Locator:
    return on_its_look(person, Family.SERIES, {Look.TODAY: old_surface.series_count})(person)


def game_list(person: Scope) -> Locator:
    return on_its_look(person, Family.SERIES, {Look.TODAY: old_surface.game_list})(person)


def listed_games(person: Scope) -> Locator:
    return game_list(person).get_by_role("listitem").get_by_role("button")


def open_the_game(person: Page, number: int = 1) -> Locator:
    """The sheet of the series' game `number`, opened from the count and the list's row."""
    series_count(person).click()
    listed_games(person).click()
    return on_its_look(person, Family.SERIES, {Look.TODAY: old_surface.game_sheet})(person, number)


def standing_rows(person: Page) -> Locator:
    return on_its_look(person, Family.SERIES, {Look.TODAY: old_surface.standing_rows})(person)


def standing_place(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES, {Look.TODAY: old_surface.standing_place})(row)


def standing_name(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES, {Look.TODAY: old_surface.standing_name})(row)


def standing_note(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES, {Look.TODAY: old_surface.standing_note})(row)


def standing_total(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES, {Look.TODAY: old_surface.standing_total})(row)


def sheet_skat_pairs(sheet: Locator) -> Locator:
    return on_its_look(sheet, Family.SERIES, {Look.TODAY: old_surface.sheet_skat_pairs})(sheet)


def sheet_taker_dots(lines: Locator) -> Locator:
    return on_its_look(lines, Family.SERIES, {Look.TODAY: old_surface.sheet_taker_dots})(lines)


def sheet_trick_count(trick: Locator) -> Locator:
    return on_its_look(trick, Family.SERIES, {Look.TODAY: old_surface.sheet_trick_count})(trick)
