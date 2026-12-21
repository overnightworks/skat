"""What the tests of the early ends (a give-up, a shortening, an abort and an open play) read on the table page."""

from functools import partial
from typing import TYPE_CHECKING, Any, ClassVar, Literal

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from skat.engine.bidding import VALID_BIDS
from skat.web.playing import TABLE_GIVE_UP_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.deal import count_tags_of
from tests.e2e.support.declaring import AuctionCall, DeclaringTable, bids, button_of, passes
from tests.e2e.support.hands import own_cards, read
from tests.e2e.support.looks import FAN_SPOTS, REQUEST, SEAT_NOTICE
from tests.e2e.support.result_card import result_stamp, result_stamp_author
from tests.e2e.support.server import AlwaysTheSameDeal
from tests.e2e.support.tables import failure_note

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from tests.e2e.support.hands import PlayingTable
    from tests.e2e.support.looks import Scope

# With the declarer's strongest cards played, neither opponent has taken a trick of this deal after two tricks, so both
# Schneider and then Schwarz are still to demand.
DEAL_WITH_SCHNEIDER_AND_SCHWARZ_STILL_OPEN_AFTER_TWO_TRICKS = 0
REFUSAL_DEAL = pytest.mark.skat_server(
    random_source=AlwaysTheSameDeal(DEAL_WITH_SCHNEIDER_AND_SCHWARZ_STILL_OPEN_AFTER_TWO_TRICKS)
)
COMMAND_FAILED = text(SOURCE_LANGUAGE, "table.commandFailed")
ACCEPT = text(SOURCE_LANGUAGE, "table.accept")
PLAY_ON = text(SOURCE_LANGUAGE, "table.playOn")
SAID_NO = text(SOURCE_LANGUAGE, "table.saidNo")
NO_ANSWER_YET = text(SOURCE_LANGUAGE, "table.noAnswerYet")
CARDS_AFTER_TWO_TRICKS = 6
NOTICE_MILLISECONDS = 4000
THREE_SECONDS_MILLISECONDS = 3000

request: Callable[[Scope], Locator] = partial(read, reader=REQUEST)
seat_notice: Callable[[Scope], Locator] = partial(read, reader=SEAT_NOTICE)
fan_spots: Callable[[Scope], Locator] = partial(read, reader=FAN_SPOTS)


def crosses(person: Page) -> Locator:
    """The marks on the page that a chair's person said no."""
    return person.get_by_title(SAID_NO, exact=True)


def unanswered(person: Page) -> Locator:
    """The marks on the page that a chair's person has not answered yet."""
    return person.get_by_title(NO_ANSWER_YET, exact=True)


def expect_no_answer_to_give(person: Page, answers: tuple[str, str] = (ACCEPT, PLAY_ON)) -> None:
    """The page offers none of the keys that answer a request."""
    for answer in answers:
        expect(button_of(person, answer)).to_have_count(0)


def opponents(table: PlayingTable) -> list[int]:
    return sorted(seat for seat in table.pages if seat != table.declarer_seat)


def expect_the_page_to_show_every_card_played(person: Page, played: int) -> None:
    """The page shows the table after `played` cards, its own hand and the other chairs' counts alike, so a tap on a
    key sends the table's latest version and is not refused as stale.
    """
    cards_left = 10 - played // 3
    expect(own_cards(person)).to_have_count(cards_left)
    expect(count_tags_of(person)).to_have_text([str(cards_left)] * 2)


def expect_the_stamp(
    table: PlayingTable, word_key: Literal["result.shortened", "result.playedOpen"], by_seat: int
) -> None:
    for person in table.everyone:
        expect(result_stamp(person)).to_contain_text(text(SOURCE_LANGUAGE, word_key))
        expect(result_stamp_author(person)).to_have_text(table.names[by_seat][0])
        expect(request(person)).to_have_count(0)


def expect_a_refused_tap_to_show_the_failure_note(person: Page, command_path: str, tap: Callable[[], None]) -> None:
    """The table refuses the command that `tap` sends to `command_path`, and the page shows its failure note."""

    def refuse(route: Route) -> None:
        route.fulfill(status=409, content_type="application/json", body="{}")

    person.route(f"**{command_path}", refuse)
    tap()
    expect(failure_note(person, COMMAND_FAILED)).to_be_visible()


class RefusingTable(DeclaringTable):
    """A table opened through the API whose special rule lets the declarer refuse an opponents' give-up. The middlehand
    bids the lowest value, so the game declared lies above it and no give-up is lost for overbidding.
    """

    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        passes("forehand"),
        passes("rearhand"),
    )
    options: ClassVar[Mapping[str, object]] = {"give_up": {"refusing_costs_schneider": True}}


@pytest.fixture
def deal_an_offer(deal_a_game: Callable[..., PlayingTable]) -> Callable[..., PlayingTable]:
    """A declared game after two tricks at a table whose declarer may refuse, at which an opponent gave up through the
    API, so every page shows the offer."""

    def deal(form_factor: dict[str, Any], *, declarer_ahead: bool = False) -> PlayingTable:
        table = deal_a_game(form_factor, declaring=RefusingTable)
        if declarer_ahead:
            table.play_until_the_declarer_takes_a_trick(at_most=CARDS_AFTER_TWO_TRICKS)
        else:
            table.play_out(CARDS_AFTER_TWO_TRICKS)
        expect_the_page_to_show_every_card_played(table.pages[table.declarer_seat], CARDS_AFTER_TWO_TRICKS)
        table.declaring.step(opponents(table)[0], TABLE_GIVE_UP_SUFFIX)
        for person in table.everyone:
            expect(request(person)).to_be_visible()
        return table

    return deal


def refuse_through_the_page(table: PlayingTable, level_key: str) -> None:
    button_of(table.pages[table.declarer_seat], level_key).click()
