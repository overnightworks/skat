import re
from typing import TYPE_CHECKING

from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.tables import expect_the_own_chair_at, sit_in

if TYPE_CHECKING:
    from playwright.sync_api import Locator

    from tests.e2e.support.looks import Scope

YOU = text(SOURCE_LANGUAGE, "result.sideYou")
WON = text(SOURCE_LANGUAGE, "result.won")
LOST = text(SOURCE_LANGUAGE, "result.lost")
OVERBID = text(SOURCE_LANGUAGE, "result.overbid")
MINUS = chr(0x2212)
WAITING_FOR_PLAYERS = text(SOURCE_LANGUAGE, "table.waitingForPlayers")
TIMES = chr(0x00D7)
CARD = old_surface.RESULT_CARD
SERIES_GONE = text(SOURCE_LANGUAGE, "table.seriesGone")


def loosely(*parts: str) -> re.Pattern[str]:
    """The parts in order, whatever whitespace the page puts between its elements."""
    return re.compile(r"^\s*" + r"\s*".join(re.escape(part) for part in parts) + r"\s*$")


def listed(names: list[str]) -> str:
    """The names as the page's German list format writes them: "Anna", "Anna und Ben", "Anna, Ben und Cleo"."""
    if len(names) < 2:
        return "".join(names)
    return ", ".join(names[:-1]) + " und " + names[-1]


def waiting_for(names: list[str]) -> str:
    return text(SOURCE_LANGUAGE, "table.waitingFor", names=listed(names))


def expect_a_new_sitter_reads_the_leaver_as_gone(sitter: Page, seat: int, leaver_name: str) -> None:
    """The person who took the leaver's chair after the hand reads the card as a watcher does, with no „Du“."""
    sit_in(sitter, seat)
    expect_the_own_chair_at(sitter, seat)
    reckoning_name = on_its_look(sitter, Family.RESULT, {Look.TODAY: old_surface.reckoning_name})
    expect(reckoning_name(sitter, seat)).to_contain_text(leaver_name)
    expect(on_its_look(sitter, Family.RESULT, {Look.TODAY: old_surface.gone_note})(sitter, seat)).to_have_text(
        SERIES_GONE
    )
    reckoning_names = on_its_look(sitter, Family.RESULT, {Look.TODAY: old_surface.reckoning_names})
    expect(reckoning_names(sitter).filter(has_text=YOU)).to_have_count(0)


def signed(number: int) -> str:
    return f"{MINUS}{-number}" if number < 0 else f"+{number}"


def expect_the_page_around_the_card(people: list[Page]) -> None:
    for person in people:
        expect(on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.card_faces})(person)).to_have_count(0)
        expect(person.locator("body")).not_to_contain_text(WAITING_FOR_PLAYERS)
        measures = on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.page_around_the_result_card})(person)
        assert not measures["scrolls"]
        bar = measures["bar"]
        card = measures["card"]
        last_row = measures["lastRow"]
        assert bar is not None
        assert last_row is not None
        assert card["y"] >= 0
        assert card["y"] + card["height"] <= bar["y"]
        assert bar["y"] + bar["height"] <= measures["viewportHeight"]
        assert last_row["y"] >= card["y"]
        assert last_row["y"] + last_row["height"] <= card["y"] + card["height"]


def expect_the_seat_tiles_inside_the_card(people: list[Page]) -> None:
    """Every seat tile of the declared result lies whole inside its card, with the card unscrolled."""
    for person in people:
        card = on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_card})(person).bounding_box()
        assert card is not None
        tiles = on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.reckoning_tiles})(person)
        expect(tiles).to_have_count(3)
        for tile in tiles.all():
            box = tile.bounding_box()
            assert box is not None
            assert box["x"] >= card["x"]
            assert box["x"] + box["width"] <= card["x"] + card["width"]
            assert box["y"] >= card["y"]
            assert box["y"] + box["height"] <= card["y"] + card["height"]


def result_card(person: Page) -> Locator:
    """The result card as a whole."""
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_card})(person)


def weiter_key(person: Scope) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.weiter_key})(person)


def ready_marks(person: Page, seat: int | None = None) -> Locator:
    """The „Weiter getippt“ mark of the chair at `seat`, or of every chair."""
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.ready_marks})(person, seat)


def seat_gain(person: Page, seat: int) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.seat_gain})(person, seat)


def seat_shares(person: Page) -> dict[int, str]:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.seat_shares})(person)


def result_value(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_value})(person)


def result_doubling(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_doubling})(person)


def result_equation(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_equation})(person)


def result_list_line(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_list_line})(person)


def result_game_line(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_game_line})(person)


def result_sub_line(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_sub_line})(person)


def result_missed_line(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_missed_line})(person)


def result_raise_line(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_raise_line})(person)


def eye_counts(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.eye_counts})(person)
