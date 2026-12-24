"""The readers of the series on the table page: its game count, the list of games, a game's sheet and the standings."""

from functools import partial
from typing import TYPE_CHECKING

from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.tables import TABLES_PATH
from tests.e2e.support.browser import pass_on
from tests.e2e.support.hands import read
from tests.e2e.support.looks import (
    BOCK_CHIP,
    CLOSED_GAMES,
    CLOSED_RANKS,
    COUNT_KEY,
    GAME_LIST,
    GAME_SHEET,
    LIST_FAILURE,
    LISTED_GAMES,
    NEWEST_CLOSED_GAME,
    NEXT_SERIES_LINE,
    SERIES_END_KEYS,
    SHEET_FAILURE,
    SKAT_PAIRS,
    STANDING_AI_MARK,
    STANDING_NAME,
    STANDING_NOTE,
    STANDING_PLACE,
    STANDING_ROWS,
    STANDING_TOTAL,
    TAKER_DOTS,
    TRICK_COUNT,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator, Page, Route

    from tests.e2e.support.looks import Scope

LIST_ROUTE = f"**{TABLES_PATH}/*{TABLE_LIST_SUFFIX}"
SHEET_ROUTE = f"{LIST_ROUTE}/*"
SEATS = 3
PUT_AWAY_PER_SEAT = 2
SERVER_ERROR = 500

series_count: Callable[[Scope], Locator] = partial(read, reader=COUNT_KEY)
bock_chip: Callable[[Scope], Locator] = partial(read, reader=BOCK_CHIP)
game_list: Callable[[Scope], Locator] = partial(read, reader=GAME_LIST)
listed_games: Callable[[Scope], Locator] = partial(read, reader=LISTED_GAMES)
game_sheet: Callable[[Scope, int], Locator] = partial(read, reader=GAME_SHEET)
sheet_skat_pairs: Callable[[Locator], Locator] = partial(read, reader=SKAT_PAIRS)
sheet_taker_dots: Callable[[Locator], Locator] = partial(read, reader=TAKER_DOTS)
sheet_trick_count: Callable[[Locator], Locator] = partial(read, reader=TRICK_COUNT)
sheet_failure: Callable[[Locator], Locator] = partial(read, reader=SHEET_FAILURE)


def server_error(route: Route) -> None:
    """Answers the read with a server error and no content."""
    route.fulfill(status=SERVER_ERROR, content_type="application/json", body="{}")


def three_putters(route: Route) -> None:
    """Answers the sheet with every seat having put two of its dealt cards away."""
    sheet = pass_on(route).json()
    dealt = [dealt["card"] for hand in sheet["cards"]["hands"] for dealt in hand["cards"]]
    sheet["cards"]["put_away"] = [
        {"seat": seat, "card": dealt[PUT_AWAY_PER_SEAT * (seat - 1) + each]}
        for seat in range(1, SEATS + 1)
        for each in range(PUT_AWAY_PER_SEAT)
    ]
    route.fulfill(json=sheet)


def open_the_game(person: Page, number: int = 1) -> Locator:
    """The sheet of the series' game `number`, opened from the count and the list's row."""
    series_count(person).click()
    listed_games(person).click()
    return game_sheet(person, number)


standing_rows: Callable[[Scope], Locator] = partial(read, reader=STANDING_ROWS)
standing_place: Callable[[Locator], Locator] = partial(read, reader=STANDING_PLACE)
standing_name: Callable[[Locator], Locator] = partial(read, reader=STANDING_NAME)
standing_note: Callable[[Locator], Locator] = partial(read, reader=STANDING_NOTE)
standing_total: Callable[[Locator], Locator] = partial(read, reader=STANDING_TOTAL)
standing_ai_mark: Callable[[Locator], Locator] = partial(read, reader=STANDING_AI_MARK)
series_end_keys: Callable[[Scope], Locator] = partial(read, reader=SERIES_END_KEYS)
next_line: Callable[[Scope], Locator] = partial(read, reader=NEXT_SERIES_LINE)
closed_ranks: Callable[[Scope], Locator] = partial(read, reader=CLOSED_RANKS)
closed_games: Callable[[Scope], Locator] = partial(read, reader=CLOSED_GAMES)
newest_closed_game: Callable[[Scope], Locator] = partial(read, reader=NEWEST_CLOSED_GAME)
list_failure: Callable[[Scope | Locator], Locator] = partial(read, reader=LIST_FAILURE)
