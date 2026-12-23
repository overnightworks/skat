"""Skat in each further language: every surface of the table passes design's render pass at each of its standard
sizes, on each look."""

from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import expect

from skat.table.auction import AuctionAction
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import old_surface
from tests.e2e.support.bidding import dealt_table, step, word_said_by
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.declaring import DeclaringTable
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.kontra import KONTRA_OPTIONS, kontra_table, say_kontra_as_an_opponent
from tests.e2e.support.lampe import room
from tests.e2e.support.looks import Look
from tests.e2e.support.render_pass import (
    FURTHER_LANGUAGES,
    SIZES,
    Allowances,
    Visit,
    assert_render_pass_of_each_text,
)
from tests.e2e.support.tables import open_new_table, sit_in, table_id_of, watch
from tests.support.played_game import CARDS_IN_A_GAME

if TYPE_CHECKING:
    from collections.abc import Callable

    from design.testing import Size
    from playwright.sync_api import Page

    from skat.web.words import Language
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

# Names of people at a table, each one the source language reads as a text of its own, so a place that shows a name
# without marking it as the person's own text fails the pass.
TABLE_OPENER = text(SOURCE_LANGUAGE, "table.dealer")
TABLE_JOINERS = (text(SOURCE_LANGUAGE, "table.push"), text(SOURCE_LANGUAGE, "table.seatFree"))


def table_while_bidding(visit: Visit) -> Page:
    opener = record_page_errors(visit.open_person(username=TABLE_OPENER, **visit.device), visit.page_errors)
    path = open_new_table(opener, visit.server)
    for seat, username in zip((2, 3), TABLE_JOINERS, strict=True):
        joiner = record_page_errors(visit.open_person(username=username, **visit.device), visit.page_errors)
        watch(joiner, visit.server, path)
        sit_in(joiner, seat)
    reader = visit.read_the_table(visit.member_of(opener), table_id_of(path))
    expect(reader.get_by_text(text(visit.language, "table.bidding"))).to_be_visible()
    return reader


def table_after_one_bid_and_one_answer(visit: Visit) -> Page:
    """The rearhand's table while the bid and the answer to it stand at their chairs."""
    table = dealt_table(
        visit.open_person,
        visit.server,
        visit.page_errors,
        visit.device,
        opener_name=TABLE_OPENER,
        joiners=TABLE_JOINERS,
    )
    step(table.middlehand, table, AuctionAction.BID, 18)
    step(table.forehand, table, AuctionAction.HOLD)
    reader = visit.read_the_table(visit.member_of(table.rearhand), table.id)
    expect(word_said_by(reader).filter(has_text=text(visit.language, "bid.hold"))).to_be_visible()
    return reader


def table_while_the_declarer_declares(visit: Visit) -> Page:
    table = DeclaringTable(
        visit.open_person,
        visit.server,
        visit.member_of,
        visit.page_errors,
        visit.device,
        joiners=TABLE_JOINERS,
        opener_name=TABLE_OPENER,
    )
    table.declare_through_the_api(action="take")
    reader = visit.read_the_table(visit.member_of(table.declarer), table.table_id)
    expect(reader.get_by_role("button", name=text(visit.language, "declare.putBack"))).to_be_visible()
    return reader


def table_in_play_with_a_kontra_said(visit: Visit) -> Page:
    table = deal_playing_table(
        visit.open_person,
        visit.server,
        visit.member_of,
        visit.page_errors,
        visit.device,
        declaring=kontra_table(KONTRA_OPTIONS),
        joiners=TABLE_JOINERS,
        opener_name=TABLE_OPENER,
    )
    say_kontra_as_an_opponent(table)
    seat = table.seat_at["middlehand"]
    reader = visit.read_the_table(visit.member_of(table.pages[seat]), table.declaring.table_id)
    expect(reader.get_by_text(text(visit.language, "kontra.kontra"), exact=False).first).to_be_visible()
    return reader


def table_on_a_result(*, waiting: bool) -> Callable[[Visit], Page]:
    """A played-out table on its result, with the forehand's weiter bar waiting for the others where `waiting`."""

    def open_it(visit: Visit) -> Page:
        table = deal_playing_table(
            visit.open_person,
            visit.server,
            visit.member_of,
            visit.page_errors,
            visit.device,
            joiners=TABLE_JOINERS,
            opener_name=TABLE_OPENER,
        )
        table.play_out(CARDS_IN_A_GAME)
        seat = table.seat_at["forehand"]
        if waiting:
            table.ready_through_the_api(seat)
        reader = visit.read_the_table(visit.member_of(table.pages[seat]), table.declaring.table_id)
        expect(old_surface.result_card(reader)).to_be_visible()
        if waiting:
            expect(reader.get_by_text(text(visit.language, "table.waitingFor", names="").strip()).first).to_be_visible()
        return reader

    return open_it


# What of the table may overflow, look by look: each entry names a box its own look draws and why it reaches past.
TABLE_ALLOWANCES = {
    Look.TODAY: Allowances(
        boxes={
            ".skat-card": "Today's two skat cards lie turned, so their corners reach past the skat's box.",
            ".chair:is(:nth-child(1), :nth-child(2))": "On a wide screen today's far chairs stand past the stage's"
            " edges over the felt's round ends, where the scenes draw them.",
            ".chair .fan-spot": "The fan of face-down cards of today's far chair spreads past the chair.",
            ".chair .count-tag": "The count of held cards of today's far chair sits past the fan it counts.",
            ".chair .mark": "The marks of today's chair hang over its edges.",
            ".chair .coaster": "The result coaster of today's chair lies over the chair's corner.",
            ".lamp": "Today's lamp stands on the felt's edge and reaches past it.",
            ".own-hand .card": "Today's hand fans its cards, so the outer ones turn past the hand's box.",
            ".lobby-badge": "The count of the waiting tables sits on the corner of the lobby key's round face.",
            ".result .stamp": "The stamp of today's result is tilted, so its corners reach past its row.",
        },
        with_content={
            ".menu-key": "The tap target of today's menu key reaches past its round glass on each side.",
        },
    ),
    Look.LAMPE: Allowances(
        boxes={
            ".lobby-key > b": "The count of the waiting tables rides the corner of lampe's lobby key.",
            ".skat-card": "Lampe's two skat cards lie turned, so their corners reach past the skat's box.",
            ".seat-stamp": "Lampe's stamp of a Kontra or Re word hangs over its chair's edge.",
            ".chair .bubble": "Lampe's auction word stands in a bubble beside its chair's portrait.",
            ".bid .scale .v .by": "Lampe's scale marks who said the standing value with a badge over that value's"
            " corner.",
        },
        with_content={
            ".lamp": "Lampe's pool of light under its lamp is wider than the lamp itself.",
            ".chair .portrait > .halo": "The brass ring and the pool of light of lampe's chair on turn reach past"
            " its portrait.",
            ".chair .tap.coaster": "The tap target of lampe's result coaster reaches past the coaster.",
        },
    ),
}

SURFACES = [
    pytest.param(table_while_bidding, id="table-bidding"),
    pytest.param(table_after_one_bid_and_one_answer, id="table-bid-answered"),
    pytest.param(table_while_the_declarer_declares, id="table-declaring"),
    pytest.param(table_in_play_with_a_kontra_said, id="table-kontra"),
    pytest.param(table_on_a_result(waiting=False), id="table-result"),
    pytest.param(table_on_a_result(waiting=True), id="table-weiter-bar-waiting"),
]


@pytest.mark.parametrize("language", FURTHER_LANGUAGES)
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("open_surface", SURFACES)
def test_each_surface_passes_the_render_pass_in_each_further_language(
    open_person: Callable[..., Page],
    open_in_language: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    open_surface: Callable[[Visit], Page],
    size: Size,
    language: Language,
    look: Look,
) -> None:
    visit = Visit(open_person, open_in_language, e2e_server, member_of, page_errors, language, size)

    page = open_surface(visit)

    expect(room(page)).to_have_count(int(look is Look.LAMPE))
    assert_render_pass_of_each_text(page, language, TABLE_ALLOWANCES[look])
