"""What every viewer reads while the declarer decides: who plays at which bid, the declarer's mark and turn, the two
others out at the moment the auction ended, and no control and no skat face for anyone else."""

from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import chairs_out_of_the_auction
from tests.e2e.support.deal import count_tags_of, skat_cards_of
from tests.e2e.support.declaring import (
    CARDS_AFTER_THE_TAKE,
    CARDS_IN_A_HAND,
    DeclaringTable,
    bid_value,
    chooses,
    discards,
    expect_no_controls,
    expect_the_declarer_mark_at,
    reload_and_wait,
)
from tests.e2e.support.hands import faces_of, own_cards
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.tables import chair_of, expect_the_turn_at

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

LONGER_THAN_THE_WON_MOMENT = 10_000


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_opponents_and_watchers_see_no_controls_and_no_skat_face_at_any_stage(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    skat = table.skat()
    onlookers = [*table.others, table.watcher]

    def expect_only_onlookers_pages() -> None:
        for person in onlookers:
            expect_no_controls(person)
            assert not faces_of(person) & skat

    expect_only_onlookers_pages()

    table.declare_through_the_api(action="take")
    expect(own_cards(table.declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect_only_onlookers_pages()

    table.declare_through_the_api(
        action="put_back",
        cards=[{"suit": suit, "rank": rank} for suit, rank in sorted(skat)],
    )
    expect(own_cards(table.declarer)).to_have_count(CARDS_IN_A_HAND)
    expect_only_onlookers_pages()

    table.declare_through_the_api(action="declare", game="null", hand=False, ouvert=False, announcement="none")
    expect_no_controls(table.declarer)
    expect_only_onlookers_pages()
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_others_see_the_declarer_decide_at_every_stage(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = DeclaringTable(open_person, e2e_server, member_of, page_errors, form_factor, hold_the_others_clock=True)
    name = table.name_of_the_declarer()
    value = table.bid_value()
    onlookers = [*table.others, table.watcher]

    def expect_the_plaque(*lines: str) -> None:
        for onlooker in onlookers:
            for line in lines:
                expect(onlooker.get_by_text(line)).to_be_visible()
            expect_the_declarer_mark_at(onlooker, table.declarer_seat)
            expect_the_turn_at(onlooker, table.declarer_seat)
            expect_no_controls(onlooker)

    expect_the_plaque(text(SOURCE_LANGUAGE, "table.playsValue", name=name, value=str(value)))
    for onlooker in onlookers:
        expect(chairs_out_of_the_auction(onlooker)).to_have_count(2)

    for onlooker in onlookers:
        onlooker.clock.run_for(LONGER_THAN_THE_WON_MOMENT)
        expect(chairs_out_of_the_auction(onlooker)).to_have_count(0)
        expect(skat_cards_of(onlooker)).to_have_count(2)
    expect_the_plaque(bid_value(value), chooses(name))

    table.declare_through_the_api(action="take")
    expect(own_cards(table.declarer)).to_have_count(CARDS_AFTER_THE_TAKE)
    expect_the_plaque(bid_value(value), discards(name))
    for onlooker in onlookers:
        expect(skat_cards_of(onlooker)).to_have_count(0)
        expect(count_tags_of(chair_of(onlooker, table.declarer_seat))).to_have_text(str(CARDS_AFTER_THE_TAKE))
        reload_and_wait(onlooker)
    expect_the_plaque(bid_value(value), discards(name))

    skat = sorted(table.skat())
    table.declare_through_the_api(action="put_back", cards=[{"suit": suit, "rank": rank} for suit, rank in skat])
    expect(own_cards(table.declarer)).to_have_count(CARDS_IN_A_HAND)
    expect_the_plaque(discards(name))

    table.declare_through_the_api(action="declare", game="null", hand=False, ouvert=False, announcement="none")
    for onlooker in onlookers:
        expect_the_declarer_mark_at(onlooker, table.declarer_seat)
        expect(onlooker.get_by_text(discards(name))).to_have_count(0)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_declarer_carries_the_mark_and_the_turn_and_keeps_the_own_plaque(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer

    expect_the_declarer_mark_at(declarer, table.declarer_seat)
    expect_the_turn_at(declarer, table.declarer_seat)
    expect(declarer.get_by_text(chooses(table.name_of_the_declarer()))).to_have_count(0)
    expect(declarer.get_by_text(bid_value(table.bid_value()))).to_be_visible()
    assert page_errors == []
