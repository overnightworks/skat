"""The tag on the two cards the declarer took from the skat, on the new look „Unter der Lampe“: it stands on exactly
those two cards of his own hand from the take until two cards lie back, through a reload, and on no other page.

The module runs on `lampe` alone, the one look that draws `SKAT_TAG`.
"""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.deal import skat_cards_of
from tests.e2e.support.declaring import (
    CARDS_AFTER_THE_TAKE,
    CARDS_IN_A_HAND,
    PUT_BACK,
    DeclaringTable,
    button_of,
    reload_and_wait,
    take_key,
)
from tests.e2e.support.hands import card_in_hand, drawn_cards_of, faces_of, own_cards, own_hand, tap
from tests.e2e.support.lampe import TABLE
from tests.e2e.support.motion import CARRIED, motion_played, watch_the_motion
from tests.e2e.support.people import PHONE, WIDTHS
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.e2e

SKAT_TAG = text(SOURCE_LANGUAGE, "table.sheetSkat")
# Whether the card a tag stands on is what lies topmost at the tag's middle: a tag under a neighbour's overlap is not,
# and neither is the tag of a card still carried into the hand.
IN_SIGHT_ON_ITS_CARD = """(tag) => {
    const box = tag.getBoundingClientRect();
    const topmost = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    return topmost !== null && topmost.closest('li') === tag.closest('li');
}"""


def skat_tags(person: Page) -> Locator:
    """The tags on `person`'s table. Beside the table the page's route announcer says the app's name, the same word."""
    return person.get_by_role("main", name=TABLE).get_by_text(SKAT_TAG, exact=True)


def tagged_cards(person: Page) -> Locator:
    return own_cards(person).filter(has=person.get_by_text(SKAT_TAG, exact=True))


def expect_the_skat_tagged(table: DeclaringTable) -> None:
    """The declarer sees a tag on each card of the skat and on no other, each in sight on its card."""
    expect(skat_tags(table.declarer)).to_have_count(len(table.skat()))
    assert faces_of(tagged_cards(table.declarer)) == table.skat()
    for tag in skat_tags(table.declarer).all():
        expect(tag).to_be_visible()
        table.declarer.wait_for_function(IN_SIGHT_ON_ITS_CARD, arg=tag.element_handle())


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_declarer_alone_sees_the_two_cards_from_the_skat_tagged_until_two_lie_back(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(skat_tags(declarer)).to_have_count(0)

    take_key(declarer).click()
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect_the_skat_tagged(table)
    for onlooker in (*table.others, table.watcher):
        expect(skat_cards_of(onlooker)).to_have_count(0)
        expect(skat_tags(onlooker)).to_have_count(0)

    reload_and_wait(declarer)
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect_the_skat_tagged(table)

    # From the left: a picked card stands raised over the strip of the card to its left.
    dealt = [card for card in drawn_cards_of(own_hand(declarer)) if card not in table.skat()]
    for card in dealt[:2]:
        tap(card_in_hand(declarer, card))
    button_of(declarer, PUT_BACK).click()
    expect(own_cards(declarer)).to_have_count(CARDS_IN_A_HAND)
    assert table.skat() <= faces_of(declarer)
    expect(skat_tags(declarer)).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("moves", [False, True], ids=["on-a-device-that-reduces-motion", "on-a-page-that-moves"])
def test_the_tags_stand_whether_or_not_the_page_carries_the_cards_into_the_hand(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], moves: bool
) -> None:
    table = deal_a_declaring_table(PHONE)
    declarer = let_it_move(table.declarer) if moves else table.declarer
    watch_the_motion(declarer)

    take_key(declarer).click()
    expect(own_cards(declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect_the_skat_tagged(table)

    carried = [played for played in motion_played(declarer) if played["piece"] == CARRIED]
    assert bool(carried) is moves
    assert page_errors == []
