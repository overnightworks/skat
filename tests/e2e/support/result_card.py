import re
from typing import TYPE_CHECKING

from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.looks import Family, Look, ResultLine, on_its_look
from tests.e2e.support.tables import expect_the_own_chair_at, sit_in

if TYPE_CHECKING:
    from collections.abc import Mapping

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
    expect(reckoning_name(sitter, seat)).to_contain_text(leaver_name)
    expect(gone_note(sitter, seat)).to_have_text(SERIES_GONE)
    expect(reckoning_names(sitter).filter(has_text=YOU)).to_have_count(0)


def signed(number: int) -> str:
    return f"{MINUS}{-number}" if number < 0 else f"+{number}"


def expect_the_page_around_the_card(people: list[Page]) -> None:
    for person in people:
        expect(card_faces(person)).to_have_count(0)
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
        card = result_card(person).bounding_box()
        assert card is not None
        tiles = reckoning_rows(person)
        expect(tiles).to_have_count(3)
        for tile in tiles.all():
            box = tile.bounding_box()
            assert box is not None
            assert box["x"] >= card["x"]
            assert box["x"] + box["width"] <= card["x"] + card["width"]
            assert box["y"] >= card["y"]
            assert box["y"] + box["height"] <= card["y"] + card["height"]


def lines(person: Scope | Locator) -> Mapping[ResultLine, str]:
    """Where each part of the card stands inside it, on `person`'s look."""
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.RESULT_LINES, Look.LAMPE: lampe.RESULT_LINES})


def result_card(person: Page) -> Locator:
    """The result card as a whole, and the scope of its parts."""
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.result_card, Look.LAMPE: lampe.result_card})(
        person
    )


def line(person: Page, part: ResultLine) -> Locator:
    return result_card(person).locator(lines(person)[part])


def seat_part(person: Page, seat: int, part: ResultLine) -> Locator:
    """A part of the card's row for the seat, such as its name or its gain."""
    row = lines(person)[ResultLine.ROW]
    return result_card(person).locator(f"{row}[data-seat='{seat}'] {lines(person)[part]}")


def weiter_key(person: Scope) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.weiter_key, Look.LAMPE: lampe.weiter_key})(
        person
    )


_READY_MARKS = {Look.TODAY: old_surface.ready_marks, Look.LAMPE: lampe.ready_marks}


def ready_marks(person: Page, seat: int | None = None) -> Locator:
    """The „Weiter getippt“ mark of the chair at `seat`, or of every chair."""
    return on_its_look(person, Family.RESULT, _READY_MARKS)(person, seat)


def card_faces(person: Page) -> Locator:
    return on_its_look(person, Family.RESULT, {Look.TODAY: old_surface.card_faces, Look.LAMPE: lampe.card_faces})(
        person
    )


def result_heading(person: Page) -> Locator:
    return line(person, ResultLine.HEADING)


def result_value(person: Page) -> Locator:
    return line(person, ResultLine.VALUE)


def result_doubling(person: Page) -> Locator:
    return line(person, ResultLine.DOUBLING)


def result_equation(person: Page) -> Locator:
    return line(person, ResultLine.EQUATION)


def result_list_line(person: Page) -> Locator:
    return line(person, ResultLine.LIST)


def result_game_line(person: Page) -> Locator:
    return line(person, ResultLine.GAME)


def result_sub_line(person: Page) -> Locator:
    return line(person, ResultLine.SUB)


def result_missed_line(person: Page) -> Locator:
    return line(person, ResultLine.MISSED)


def result_raise_line(person: Page) -> Locator:
    return line(person, ResultLine.RAISE)


def result_stamp(person: Page) -> Locator:
    return line(person, ResultLine.STAMP)


def result_stamp_author(person: Page) -> Locator:
    """The face of the seat whose decision ended the game, in its stamp."""
    return line(person, ResultLine.STAMP_AUTHOR)


def result_deciding_cards(person: Page) -> Locator:
    """The cards of the trick that decided the game early."""
    return line(person, ResultLine.DECIDING)


def result_deciding_seals(person: Page) -> Locator:
    """The seals on the deciding trick: one, on the card that took it."""
    return line(person, ResultLine.SEAL)


def result_chips(person: Page) -> Locator:
    """The tags of the game and the doublings, one element each."""
    return line(person, ResultLine.CHIPS)


def result_eyes(person: Page) -> Locator:
    """The card points of both sides, which a game decided by no card points does not show."""
    return line(person, ResultLine.EYES)


def eye_counts(person: Page) -> Locator:
    return line(person, ResultLine.EYE_COUNTS)


def reckoning_rows(person: Page) -> Locator:
    return line(person, ResultLine.ROW)


def reckoning_names(person: Page) -> Locator:
    return line(person, ResultLine.NAME)


def reckoning_name(person: Page, seat: int) -> Locator:
    return seat_part(person, seat, ResultLine.NAME)


def gone_note(person: Page, seat: int) -> Locator:
    """The note in the seat's reckoning name that its person left the series."""
    return seat_part(person, seat, ResultLine.GONE)


def seat_gain(person: Page, seat: int) -> Locator:
    return seat_part(person, seat, ResultLine.GAIN)


_ROW_GAINS = """(card, [row, gain]) => Object.fromEntries([...card.querySelectorAll(row)].map(one => [
    one.dataset.seat,
    one.querySelector(gain).textContent.trim().replace(/\\s+/g, ' '),
]))"""


def seat_shares(person: Page) -> dict[int, str]:
    """The share each seat's row of the card shows, in one round trip."""
    parts = lines(person)
    shares: dict[str, str] = result_card(person).evaluate(_ROW_GAINS, [parts[ResultLine.ROW], parts[ResultLine.GAIN]])
    return {int(seat): share for seat, share in shares.items()}
