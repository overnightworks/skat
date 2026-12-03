"""The running points a table counts while a game runs, as each viewer reads them in the summary."""

from typing import TYPE_CHECKING

from playwright.sync_api import Locator, Page, expect

from skat.web.words import SOURCE_LANGUAGE, text

if TYPE_CHECKING:
    from tests.e2e.support.hands import PlayingTable

WE = text(SOURCE_LANGUAGE, "play.sideUs")
THEY = text(SOURCE_LANGUAGE, "play.sideThem")
YOU = text(SOURCE_LANGUAGE, "result.sideYou")
OPPONENTS = text(SOURCE_LANGUAGE, "result.sideThem")


def points_of(person: Page) -> Locator:
    return person.get_by_role("group", name=text(SOURCE_LANGUAGE, "result.trickPoints"), exact=True)


def sides_as_seen_by(table: PlayingTable, person: Page) -> tuple[str, str]:
    declarer = table.names[table.declarer_seat]
    if person is table.watcher:
        return declarer, THEY
    if person is table.pages[table.declarer_seat]:
        return YOU, OPPONENTS
    return declarer, WE


def expect_the_bar(table: PlayingTable, declarer_points: int, opponents_points: int) -> None:
    for person in table.everyone:
        declarer_side, opponents_side = sides_as_seen_by(table, person)
        for side, points in ((declarer_side, declarer_points), (opponents_side, opponents_points)):
            counted = text(SOURCE_LANGUAGE, "result.sidePoints", side=side, points=str(points))
            expect(points_of(person).get_by_text(counted, exact=True)).to_be_visible()
