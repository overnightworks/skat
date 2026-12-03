"""The readers of the series on the table page: its game count, the list of games, a game's sheet and the standings."""

from functools import partial
from typing import TYPE_CHECKING

from tests.e2e.support import old_surface
from tests.e2e.support.hands import read
from tests.e2e.support.looks import (
    BOCK_CHIP,
    COUNT_KEY,
    GAME_LIST,
    GAME_SHEET,
    LISTED_GAMES,
    SHEET_FAILURE,
    SKAT_PAIRS,
    TAKER_DOTS,
    TRICK_COUNT,
    Family,
    Look,
    on_its_look,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator, Page

    from tests.e2e.support.looks import Scope

series_count: Callable[[Scope], Locator] = partial(read, reader=COUNT_KEY)
bock_chip: Callable[[Scope], Locator] = partial(read, reader=BOCK_CHIP)
game_list: Callable[[Scope], Locator] = partial(read, reader=GAME_LIST)
listed_games: Callable[[Scope], Locator] = partial(read, reader=LISTED_GAMES)
game_sheet: Callable[[Scope, int], Locator] = partial(read, reader=GAME_SHEET)
sheet_skat_pairs: Callable[[Locator], Locator] = partial(read, reader=SKAT_PAIRS)
sheet_taker_dots: Callable[[Locator], Locator] = partial(read, reader=TAKER_DOTS)
sheet_trick_count: Callable[[Locator], Locator] = partial(read, reader=TRICK_COUNT)
sheet_failure: Callable[[Locator], Locator] = partial(read, reader=SHEET_FAILURE)


def open_the_game(person: Page, number: int = 1) -> Locator:
    """The sheet of the series' game `number`, opened from the count and the list's row."""
    series_count(person).click()
    listed_games(person).click()
    return game_sheet(person, number)


def standing_rows(person: Page) -> Locator:
    return on_its_look(person, Family.SERIES_END, {Look.TODAY: old_surface.standing_rows})(person)


def standing_place(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES_END, {Look.TODAY: old_surface.standing_place})(row)


def standing_name(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES_END, {Look.TODAY: old_surface.standing_name})(row)


def standing_note(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES_END, {Look.TODAY: old_surface.standing_note})(row)


def standing_total(row: Locator) -> Locator:
    return on_its_look(row, Family.SERIES_END, {Look.TODAY: old_surface.standing_total})(row)
