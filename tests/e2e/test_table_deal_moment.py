"""The deal as a seated player's page of the new look sees it: the page holds every card at once, and its bid control
waits until the cards have landed, a tap or a key press. Meanwhile the felt lights the deal's steps and the badge names
who gives which game, and a bid that arrives stands beside the steps."""

from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.table.auction import AuctionAction
from skat.web.words import LANGUAGES, SOURCE_LANGUAGE, text
from tests.e2e.support import lampe
from tests.e2e.support.bidding import bid_bar_of, gives, step, table_by_position
from tests.e2e.support.boxes import covered_by
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.deal import count_tags_of, skat_cards_of
from tests.e2e.support.motion import hold_the_clock, run_until, run_while
from tests.e2e.support.people import PHONE, SMALL_PHONE, WIDTHS
from tests.e2e.support.tables import open_new_table, sit_through_the_api, table_answer, table_id_of, watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from skat.web.words import Language
    from tests.e2e.support.server import RunningServer

pytestmark = pytest.mark.e2e

# Whether the bid control waits is no matter of the width, so its proof runs at one.
ONE_WIDTH = [pytest.param(PHONE, id="390")]
# A phone held upright, whose header is short of room for the badge: the narrowest one, one whose page is so low for
# its width that the sheet stands narrower than the screen, one a little narrower than the sheet, and a common one,
# as wide as the sheet.
UPRIGHT_PHONES = [
    pytest.param(SMALL_PHONE, id="360x740"),
    pytest.param({**PHONE, "viewport": {"width": 375, "height": 635}}, id="375x635"),
    pytest.param({**PHONE, "viewport": {"width": 375, "height": 812}}, id="375x812"),
    pytest.param(PHONE, id="390x844"),
]
PLAYERS = ("anna", "ben", "cleo")
# Three at a table whose names an upright phone's badge cannot hold, whoever of them gives, and three whose names it
# holds: first names of seven letters, as most people bear them, and wide ones among those. In the language whose verb
# is longest none of the three would stand whole in a header as narrow as the low page's sheet, at the size of a phone
# as wide as the sheet on one a little narrower, or with the display face's spacing on the narrowest, so the case's
# outcome does not hang on the lot that draws the dealer.
LONG_NAMES = ("maximiliane-katharina", "friedrich-wilhelm", "annegret-hildegard")
SHORT_NAMES = ("Susanne", "Manfred", "Johanna")
MOVES = "no-preference"
ASKS_FOR_LESS = "reduce"
SKAT = text(SOURCE_LANGUAGE, "table.sheetSkat")


def expect_every_card(page: Page, answer: dict[str, Any], language: Language = SOURCE_LANGUAGE) -> None:
    """The page, which reads in `language`, shows the own hand, the other chairs' counts and the skat as the server's
    answer holds them."""
    others = [str(chair["hand"]["card_count"]) for chair in answer["chairs"] if not chair["is_mine"]]
    expect(lampe.own_cards(page, language)).to_have_count(len(answer["hand"]["own_cards"]))
    expect(count_tags_of(page)).to_have_text(others)
    expect(skat_cards_of(page)).to_have_count(answer["hand"]["skat_count"])


def dealt_while_a_page_looks_on(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    *,
    reduced_motion: str = MOVES,
    names: tuple[str, str, str] = PLAYERS,
    language: Language = SOURCE_LANGUAGE,
) -> tuple[Page, tuple[Page, Page]]:
    """A seated player's page that looked on while its table's hand was dealt and holds every card of it, with a clock
    only the test moves, and the pages of the two who sit with him at the table, which deal nothing. The three are
    called `names`, and the page that looked on reads in `language`."""

    def person(username: str, **options: Any) -> Page:
        return record_page_errors(open_person(username=username, **options, **form_factor), page_errors)

    opener = person(names[0])
    path = open_new_table(opener, server)
    seen, third = person(names[1], reduced_motion=reduced_motion, locale=language), person(names[2])
    hold_the_clock(seen)
    for looker in (seen, third):
        watch(looker, server, path)
    sit_through_the_api(seen, server, path, 2)
    # The sit that fills the third chair deals.
    sit_through_the_api(third, server, path, 3)
    expect_every_card(seen, table_answer(seen, server, table_id_of(path)), language)
    return seen, (opener, third)


def page_that_sees_the_deal(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    *,
    reduced_motion: str = MOVES,
) -> Page:
    """A seated player's page that looked on while its table's hand was dealt, as `dealt_while_a_page_looks_on` sets
    it up."""
    seen, _others = dealt_while_a_page_looks_on(
        open_person, server, page_errors, form_factor, reduced_motion=reduced_motion
    )
    return seen


def dealer_and_game(page: Page, server: RunningServer, language: Language = SOURCE_LANGUAGE) -> tuple[str, str]:
    """Of the deal the page saw: the name of the one who gives, and the line that says in `language` which game of the
    series it is."""
    answer = table_answer(page, server, table_id_of(urlsplit(page.url).path))
    dealer = next(chair for chair in answer["chairs"] if chair["seat"] == answer["hand"]["dealer_seat"])
    return dealer["occupant_name"], text(language, "table.seriesGame", game=str(answer["series"]["game_number"]))


def deal_lines(page: Page, server: RunningServer, language: Language = SOURCE_LANGUAGE) -> list[str]:
    """What the badge says in `language` of the deal the page saw: who gives, over which game of the series it is."""
    dealer, game = dealer_and_game(page, server, language)
    return [gives(dealer, language), game]


def expect_the_deal_shown(page: Page, server: RunningServer) -> None:
    """The felt names the deal's four steps and the badge says who gives which game."""
    skat = table_answer(page, server, table_id_of(urlsplit(page.url).path))["hand"]["skat_count"]
    expect(lampe.deal_steps(page)).to_have_text(["3", f"{SKAT} {skat}", "4", "3"])
    expect(lampe.badge_lines(page)).to_have_text(deal_lines(page, server))


def expect_no_deal_shown(page: Page, server: RunningServer, language: Language = SOURCE_LANGUAGE) -> None:
    """The felt names no step, and the badge of the page, which reads in `language`, says nothing of the deal."""
    expect(lampe.deal_steps(page)).to_have_count(0)
    expect(lampe.badge_lines(page)).not_to_have_text(deal_lines(page, server, language))


def play_to_the_bid_control(page: Page) -> None:
    run_until(page, bid_bar_of(page), 1)


def tap_the_page(page: Page) -> None:
    size = page.viewport_size
    assert size is not None
    page.mouse.click(size["width"] / 2, size["height"] / 2)


def press_a_key(page: Page) -> None:
    page.keyboard.press("Tab")


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_page_that_moves_gets_the_bid_control_only_once_the_clock_has_passed_the_deal(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)

    expect(bid_bar_of(seen)).to_have_count(0)
    assert run_until(seen, bid_bar_of(seen), 1) > 0


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_the_lit_step_goes_through_the_four_in_order_while_the_clock_moves_through_the_deal(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)
    lit: list[int] = []

    def the_deal_plays() -> bool:
        step = lampe.lit_deal_step(seen)
        if step is not None and step not in lit[-1:]:
            lit.append(step)
        return bid_bar_of(seen).count() == 0

    run_while(seen, the_deal_plays, "the bid control")

    assert lit == [0, 1, 2, 3]


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
@pytest.mark.parametrize(
    "end_the_deal",
    [pytest.param(play_to_the_bid_control, id="its last part"), pytest.param(tap_the_page, id="a tap on the page")],
)
def test_the_felt_names_the_steps_and_the_badge_the_dealer_and_the_game_until_the_deal_is_over(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    end_the_deal: Callable[[Page], None],
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)
    expect_the_deal_shown(seen, e2e_server)

    end_the_deal(seen)

    expect_no_deal_shown(seen, e2e_server)


@pytest.mark.parametrize(
    ("names", "language", "name_stands_whole"),
    [
        *(
            pytest.param(SHORT_NAMES, language, True, id=f"a-short-name-stands-whole-in-{language}")
            for language in LANGUAGES
        ),
        pytest.param(LONG_NAMES, SOURCE_LANGUAGE, False, id="a-long-name-gives-way"),
    ],
)
@pytest.mark.parametrize("form_factor", UPRIGHT_PHONES)
def test_only_a_long_dealers_name_gives_way_in_an_upright_phones_badge_and_the_headers_keys_keep_their_width(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    names: tuple[str, str, str],
    language: Language,
    name_stands_whole: bool,
) -> None:
    # Nobody looks on: the watchers' count reads 0, as wide as one figure gets, which leaves the badge the least room.
    seen, _others = dealt_while_a_page_looks_on(
        open_person, e2e_server, page_errors, form_factor, names=names, language=language
    )
    dealer, game = dealer_and_game(seen, e2e_server, language)
    who_gives = gives(dealer, language)
    around_the_name = who_gives.replace(dealer, "").strip()
    expect(lampe.badge_lines(seen)).to_have_text([who_gives, game])

    name, around, game_line = lampe.phrases_in_the_badge(seen, [dealer, around_the_name, game])
    keys_while_dealing = lampe.header_key_widths(seen)
    tap_the_page(seen)
    expect_no_deal_shown(seen, e2e_server, language)

    assert [name["whole"], around["whole"], game_line["whole"]] == [name_stands_whole, True, True]
    # Three rows at most: who gives in one, the game line in up to two.
    assert len(name["rows"]) == 1
    assert around["rows"] == name["rows"]
    assert len(game_line["rows"]) <= 2
    assert lampe.header_key_widths(seen) == keys_while_dealing


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_bid_that_arrives_while_the_page_deals_stands_with_its_bidder_and_duel_clear_of_the_steps_and_the_skat(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen, others = dealt_while_a_page_looks_on(open_person, e2e_server, page_errors, form_factor)
    table = table_by_position(e2e_server, table_id_of(urlsplit(seen.url).path), (seen, *others), seen)

    step(table.middlehand, table, AuctionAction.BID, VALID_BIDS[0])

    for part in lampe.STANDING_BID:
        expect(seen.locator(part)).to_be_visible()
    assert covered_by(seen, lampe.DEAL_STEP_ROW, lampe.STANDING_BID) == []
    assert covered_by(seen, lampe.SKAT_PLACE, lampe.STANDING_BID) == []


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_page_that_asks_for_less_motion_shows_no_step_and_no_deal_in_its_badge(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor, reduced_motion=ASKS_FOR_LESS)

    expect_no_deal_shown(seen, e2e_server)


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
@pytest.mark.parametrize(
    "end_the_deal",
    [pytest.param(tap_the_page, id="a tap on the page"), pytest.param(press_a_key, id="a key press")],
)
def test_the_bid_control_stands_while_the_clock_still_stands_inside_the_deal_right_after(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    end_the_deal: Callable[[Page], None],
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)
    expect(bid_bar_of(seen)).to_have_count(0)

    end_the_deal(seen)

    expect(bid_bar_of(seen)).to_have_count(1)


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_modifier_key_pressed_alone_leaves_the_bid_control_waiting_for_the_deal(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)

    seen.keyboard.press("Shift")

    assert run_until(seen, bid_bar_of(seen), 1) > 0


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_page_that_asks_for_less_motion_gets_the_bid_control_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor, reduced_motion=ASKS_FOR_LESS)

    expect(bid_bar_of(seen)).to_have_count(1)


@pytest.mark.parametrize("form_factor", ONE_WIDTH)
def test_a_reload_inside_the_deal_brings_the_bid_control_at_once(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    seen = page_that_sees_the_deal(open_person, e2e_server, page_errors, form_factor)
    expect(bid_bar_of(seen)).to_have_count(0)

    seen.reload()

    expect(bid_bar_of(seen)).to_have_count(1)
