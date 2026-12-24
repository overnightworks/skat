from typing import TYPE_CHECKING, ClassVar

from skat.engine.bidding import VALID_BIDS
from skat.engine.kontra import Word
from skat.web.kontra import TABLE_KONTRA_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import AuctionCall, DeclaringTable, bids, command_numbers, holds, passes
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from collections.abc import Mapping

    from playwright.sync_api import Locator, Page

    from tests.e2e.support.hands import PlayingTable

KONTRA_OPTIONS = {"sayer": "any-opponent", "reach": "kontra-re", "deadline": "own-card"}
# Only an opponent who bid says Kontra, and the declarer answers with Re.
BIDDERS_ONLY_OPTIONS = {"sayer": "bidders-only", "reach": "kontra-re", "deadline": "own-card"}
FIRST_CARD_OPTIONS = {**BIDDERS_ONLY_OPTIONS, "deadline": "first-card"}


class KontraTable(DeclaringTable):
    """A table opened through the API with Kontra and Re."""

    options: ClassVar[Mapping[str, object]] = {"kontra": BIDDERS_ONLY_OPTIONS}


def kontra_table(kontra_options: Mapping[str, object]) -> type[KontraTable]:
    """The Kontra table whose rule is `kontra_options`."""

    class OptionedKontraTable(KontraTable):
        options: ClassVar[Mapping[str, object]] = {"kontra": kontra_options}

    return OptionedKontraTable


class ContestedTable(KontraTable):
    """The forehand holds at the first bid and drops out at the second; the rearhand passes at once."""

    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        holds("forehand"),
        bids("middlehand", VALID_BIDS[-1]),
        passes("forehand"),
        passes("rearhand"),
    )


class LeadingTable(KontraTable):
    """The forehand outbids the middlehand, so the declarer leads and the middlehand may say Kontra."""

    declarer_position = "forehand"
    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        holds("forehand"),
        passes("middlehand"),
        passes("rearhand"),
    )


class FirstCardTable(ContestedTable):
    """The forehand bid and leads; the first card waits for its word."""

    options: ClassVar[Mapping[str, object]] = {"kontra": FIRST_CARD_OPTIONS}


class LeadingFirstCardTable(LeadingTable):
    """The declarer leads; the first card waits for the middlehand's word."""

    options: ClassVar[Mapping[str, object]] = {"kontra": FIRST_CARD_OPTIONS}


def say_kontra_as_an_opponent(table: PlayingTable) -> None:
    say_the_word(table, table.seat_at["forehand"], Word.KONTRA)


def say_re_as_the_declarer(table: PlayingTable) -> None:
    say_the_word(table, table.declarer_seat, Word.RE)


def say_the_word(table: PlayingTable, seat: int, word: Word) -> None:
    """The seat answers with `word`, the one the server offers it now."""
    view = table.view(seat)
    assert view["hand"]["playing"]["kontra"]["my_word"] == word
    body = {
        "command_id": f"kontra-result-word-{next(command_numbers):04d}",
        "version": view["version"],
        "word": word.value,
    }
    table.declaring.sessions[seat].post(f"{table.declaring.api_path}{TABLE_KONTRA_SUFFIX}", body)
    assert table.playing()["kontra"]["factor"] == word.factor


def says_kontra(table: PlayingTable) -> Page:
    """The page of the opponent who bid."""
    return table.pages[table.seat_at["forehand"]]


def kontra_sayer(table: PlayingTable) -> str:
    return table.names[table.seat_at["forehand"]]


def stamp(person: Page, sayer: str, word: str) -> Locator:
    """The stamp that tells who said the word."""
    return person.get_by_role("img", name=text(SOURCE_LANGUAGE, "kontra.saidBy", name=sayer, word=word), exact=True)


def stamps_after_the_moment(person: Page) -> int:
    """How many stamps of a word stand once its moment is over: today's has left, lampe's stays at the sayer's chair."""
    return on_its_look(person, Family.KONTRA, {Look.TODAY: 0, Look.LAMPE: 1})


def plaque_line(person: Page, word: str, factor: int) -> Locator:
    """The plaque's line of the last word said with the factor it counts."""
    return person.get_by_text(text(SOURCE_LANGUAGE, "kontra.plaque", word=word, factor=str(factor)), exact=True)


def decline_of(word: str) -> str:
    return text(SOURCE_LANGUAGE, "kontra.decline", word=word)
