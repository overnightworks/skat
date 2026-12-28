"""The look „Unter der Lampe“ as the end-to-end helpers read it.

Each function has the name and parameters of today's reader in `old_surface`, and `looks.on_its_look` picks one of
the two for a page. The look tells every part by role and name; a chair's seat number and its plate, which no role
or name tells apart, are read from the chair's markup.
"""

import re
from typing import TYPE_CHECKING, Any

from playwright.sync_api import Locator, expect

from skat.engine.bidding import VALID_BIDS
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.looks import (
    AGENTS_PANEL,
    BOCK_CHIP,
    CARD_FACES,
    CARD_IN_HAND,
    CARDS_DRAWN,
    CARDS_TO_PLAY_NOW,
    CLOSED_GAMES,
    CLOSED_RANKS,
    COUNT_KEY,
    FAN_SPOTS,
    FELT_CARDS,
    FELT_FACES,
    GAME_LIST,
    GAME_SHEET,
    HOLES_CLOSED,
    LAST_TRICK_KEY,
    LAST_TRICK_PILE,
    LIST_FAILURE,
    LISTED_GAMES,
    NEWEST_CLOSED_GAME,
    NEXT_SERIES_LINE,
    OPEN_HAND_CARDS,
    OPEN_HANDS,
    OWN_CARDS,
    OWN_HAND,
    PILE_TRICKS,
    PILES,
    PLAQUE,
    PLAYABLE_CARDS,
    REQUEST,
    ROOM_IN_MOTION,
    SEAT_ATTRIBUTE,
    SEAT_NOTICE,
    SERIES_END_KEYS,
    SERIES_LIST,
    SHEET_FAILURE,
    SKAT_PAIRS,
    STANDING_AI_MARK,
    STANDING_NAME,
    STANDING_NOTE,
    STANDING_PLACE,
    STANDING_ROWS,
    STANDING_TOTAL,
    STRIP_POINT,
    TAKER_DOTS,
    TILE_BOXES,
    TRICK_COUNT,
    WATCH_THE_HOLES,
    Reader,
    ResultLine,
    cards_drawn,
    game_list,
    game_sheet,
    holes_closed,
    occupied_boxes,
    sheet_skat_pairs,
    sheet_taker_dots,
    sheet_trick_count,
    watch_the_holes,
)
from tests.e2e.support.standing_row import standing_ai_mark, standing_place, standing_total

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from playwright.sync_api import Page

    from skat.table.records import PlanMode
    from skat.web.words import Language
    from tests.e2e.support.looks import Scope

TABLE = text(SOURCE_LANGUAGE, "table.landmark")
MENU = text(SOURCE_LANGUAGE, "table.menu")
ACCOUNT = text(SOURCE_LANGUAGE, "account.title")
AGENTS = text(SOURCE_LANGUAGE, "table.agents")
TRICK = text(SOURCE_LANGUAGE, "play.trick")
LAST_TRICK = text(SOURCE_LANGUAGE, "play.lastTrick")
RESULT = text(SOURCE_LANGUAGE, "result.cardName")
WEITER = text(SOURCE_LANGUAGE, "table.weiter")
READY_MARK = text(SOURCE_LANGUAGE, "table.readyMark")
ALWAYS = text(SOURCE_LANGUAGE, "table.always")
# A chair's name lists its facts, joined by commas, from who sits there to whether the chair is on turn.
_ON_TURN = re.compile(rf", {re.escape(text(SOURCE_LANGUAGE, 'table.chairOnTurn'))}$")
_OWN = re.compile(rf"^{re.escape(text(SOURCE_LANGUAGE, 'table.sideYou'))}(,|$)")
_DEALT = re.compile(
    "|".join(
        re.escape(text(SOURCE_LANGUAGE, f"game.{position}")) for position in ("forehand", "middlehand", "rearhand")
    )
)


def room(scope: Scope) -> Locator:
    """The room, found by its look and not by its landmark's name, which reads in the page's language."""
    return scope.locator("main[data-look='lampe']")


def header(scope: Scope) -> Locator:
    return room(scope).locator(".top")


def wood(scope: Scope) -> Locator:
    return room(scope).locator(".wood")


def chairs(scope: Scope) -> Locator:
    """The table's chairs, the only groups of the room that carry a seat."""
    return room(scope).get_by_role("group").and_(scope.locator(f"[{SEAT_ATTRIBUTE}]"))


def chair(scope: Scope, seat: int) -> Locator:
    return chairs(scope).and_(scope.locator(f"[{SEAT_ATTRIBUTE}='{seat}']"))


def plate(scope: Scope, seat: int) -> Locator:
    """The chair's plate, whose text says who sits there."""
    return chair(scope, seat).locator(".plate")


def agent_mark(scope: Scope, seat: int) -> Locator:
    """The mark on the plate of the chair at `seat` that tells an agent holds it."""
    return plate(scope, seat).locator(".ki")


def thinking_eyes(scope: Scope, seat: int) -> Locator:
    """The eyes of the agent at `seat` while they show that it thinks; the page hides them from a screen reader."""
    return chair(scope, seat).locator(".agent-eyes[data-thinking='true']")


def stopped_line(scope: Scope, seat: int) -> Locator:
    """The line under the name of the agent at `seat` that says why its turns do not answer."""
    return chair(scope, seat).locator(".stopped")


def tile_boxes(scope: Scope) -> list[dict[str, float]]:
    """The box of each occupied chair's portrait, in seat order."""
    return occupied_boxes(chairs(scope), occupied=".portrait .avatar, .portrait svg.agent", tile=".portrait")


def own_chair(scope: Scope) -> Locator:
    return scope.get_by_role("main", name=TABLE).get_by_role("group", name=_OWN)


def turn_chair(scope: Scope) -> Locator:
    return scope.get_by_role("main", name=TABLE).get_by_role("group", name=_ON_TURN)


def expect_the_turn_at_the_own_chair(scope: Scope) -> None:
    expect(own_chair(scope)).to_have_accessible_name(_ON_TURN)


def expect_the_own_chair_off_turn(scope: Scope) -> None:
    expect(own_chair(scope)).not_to_have_accessible_name(_ON_TURN)


def expect_the_own_chair_in_view(scope: Scope) -> None:
    """The own chair's name and position mark are visible, and at each one's centre the topmost thing is the chair's."""
    chair_at_hand = own_chair(scope)
    for part in (chair_at_hand.locator(".name"), chair_at_hand.locator(".pos")):
        expect(part).to_be_visible()
        part.scroll_into_view_if_needed()
        covering = part.evaluate(
            """(part, chair) => {
                const box = part.getBoundingClientRect();
                const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
                return top !== null && chair.contains(top) ? null : top?.outerHTML.slice(0, 120) ?? "nothing";
            }""",
            chair_at_hand.element_handle(),
        )
        assert covering is None, f"the own chair is covered by {covering}"


def expect_the_header_and_the_own_chair_in_the_viewport(scope: Scope) -> None:
    """The header's lobby key and the own chair lie inside the screen, so the room stands where it was drawn."""
    expect(scope.locator(".lobby-key")).to_be_in_viewport()
    expect(own_chair(scope)).to_be_in_viewport()


def position_marks(scope: Scope) -> Locator:
    """The chairs whose name tells their position in the hand dealt."""
    return scope.get_by_role("main", name=TABLE).get_by_role("group", name=_DEALT)


def skat_cards(scope: Scope) -> Locator:
    """The cards of the skat lying face down on the felt."""
    return room(scope).locator(".skat-card")


def count_tags(scope: Scope | Locator) -> Locator:
    """The number each other chair shows beside the cards it holds."""
    return scope.locator(".backs b")


def dealer_marks(scope: Scope | Locator) -> Locator:
    """The marks that name a chair as the one that gives."""
    return scope.locator(".tag.dealer")


def role_marks(scope: Scope | Locator) -> Locator:
    """The marks that name a chair as the one that plays or one that defends."""
    return scope.locator(".tag.role")


def waits_marks(scope: Scope | Locator) -> Locator:
    """The marks that say a chair waits for the viewer."""
    return scope.locator(".tag.waits")


def counter_word(scope: Scope) -> Locator:
    """What the badge says while the hand is bid."""
    return scope.get_by_role("main", name=TABLE).locator(".badge .says b")


def badge_lines(scope: Scope) -> Locator:
    """The lines the badge says, one under the other: while the page deals, who gives and which game of the series."""
    return room(scope).locator(".badge .says > *")


# How the badge draws each phrase it is asked for: the rows the phrase's text takes, as their tops in whole pixels, and
# whether every row lies inside the badge's box and the box of each element around the phrase that cuts what it cannot
# hold. What an ellipsis or a clamp cuts off is still laid out, past the box that cuts it. An ellipsis leaves the text
# wider than its box by what is missing, however little, so a row that reaches past a box's side at all is cut. A
# clamp leaves a whole row under its box, and a row whose type is higher than its line reaches over the line's box
# while it is whole, so there a row's middle says whether the box holds it.
PHRASES_IN_THE_BADGE = """(phrases) => {
    const badge = document.querySelector("main[data-look='lampe'] .badge");
    const inside = (row, box) => {
        const middle = (row.top + row.bottom) / 2;
        return row.left >= box.left && row.right <= box.right && middle >= box.top && middle <= box.bottom;
    };
    const boxesThatCut = (text) => {
        const boxes = [badge.getBoundingClientRect()];
        for (let holder = text.parentElement; holder !== badge; holder = holder.parentElement) {
            if (getComputedStyle(holder).overflowX !== "visible") boxes.push(holder.getBoundingClientRect());
        }
        return boxes;
    };
    const texts = [];
    const walker = document.createTreeWalker(badge, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) texts.push(walker.currentNode);
    return phrases.map((phrase) => {
        const text = texts.find((each) => each.data.includes(phrase));
        const range = document.createRange();
        range.setStart(text, text.data.indexOf(phrase));
        range.setEnd(text, text.data.indexOf(phrase) + phrase.length);
        const rows = [...range.getClientRects()];
        const boxes = boxesThatCut(text);
        return {
            rows: [...new Set(rows.map((row) => Math.round(row.top)))],
            whole: rows.every((row) => boxes.every((box) => inside(row, box))),
        };
    });
}"""


def phrases_in_the_badge(page: Page, phrases: list[str]) -> list[dict[str, Any]]:
    """How the badge draws each of `phrases`, which it must say: the rows it takes and whether it stands whole."""
    return page.evaluate(PHRASES_IN_THE_BADGE, phrases)


def header_key_widths(scope: Scope) -> list[float]:
    """How wide each key of the header stands: the lobby key and what the tools hold."""
    keys = header(scope).locator(".lobby-key, .tools > *")
    return keys.evaluate_all("keys => keys.map((key) => key.getBoundingClientRect().width)")


def deal_steps(scope: Scope) -> Locator:
    """The steps of the deal on the felt in the order they are dealt, while the page deals."""
    return room(scope).locator(".dealsteps span")


def lit_deal_step(scope: Scope) -> int | None:
    """Which step of the deal is lit now, counted from the first; none while none is."""
    lit = deal_steps(scope).evaluate_all("steps => steps.findIndex((step) => step.dataset.state === 'lit')")
    return None if lit < 0 else lit


# The deal's step row and the skat's place on the felt, and what stands of a bid there: its value, who said it and the
# duel. Selectors, so that their boxes are read in one pass.
DEAL_STEP_ROW = ".dealsteps"
SKAT_PLACE = ".skat"
STANDING_BID = (".standing .value", ".standing .by", ".standing .duel")


def watchers(scope: Scope) -> Locator:
    """The count of people who watch, beside the table's menu key."""
    return scope.get_by_role("main", name=TABLE).locator(".watchers b")


def menu_key(scope: Scope) -> Locator:
    return scope.get_by_role("main", name=TABLE).get_by_role("button", name=MENU)


def table_menu(scope: Scope) -> Locator:
    return scope.get_by_role("main", name=TABLE).get_by_role("dialog", name=MENU)


def account_panel(scope: Scope) -> Locator:
    return scope.get_by_role("main", name=TABLE).get_by_role("dialog", name=ACCOUNT)


def agents_panel(scope: Scope) -> Locator:
    return scope.get_by_role("main", name=TABLE).get_by_role("dialog", name=AGENTS)


def agent_row_turn_state(scope: Scope, name: str) -> Locator:
    """The part the agents panel's row of the agent `name` shows for the outcome its runner stated."""
    return agents_panel(scope).locator(".agent", has_text=name).locator(".turn-state")


def chairs_out(scope: Scope) -> Locator:
    """The chairs that are out of the auction."""
    return chairs(scope).and_(scope.locator("[data-out='true']"))


def pass_marks(scope: Scope, seat: int | None = None) -> Locator:
    """A chair's pass mark, or every chair's."""
    return (scope if seat is None else chair(scope, seat)).locator(".pass-mark")


def bubbles(scope: Scope, seat: int) -> Locator:
    return chair(scope, seat).locator(".bubble")


def push_bubbles(scope: Scope) -> Locator:
    """The „Schieben“ bubbles of the chairs that pushed."""
    return scope.get_by_role("main", name=TABLE).locator(".chair .bubble.pushed")


def words_said(scope: Scope, seat: int | None = None) -> Locator:
    """The auction word a chair says in its bubble, or every chair's."""
    return (scope if seat is None else chair(scope, seat)).locator(".bubble .said")


def expect_the_pass_said(scope: Scope, seat: int) -> None:
    """The chair at `seat` says „Weg“: its mark is a cross, so its name tells the word."""
    said = re.compile(rf"\b{re.escape(text(SOURCE_LANGUAGE, 'table.pass'))}(,|$)")
    expect(chair(scope, seat)).to_have_accessible_name(said)


def standing_bid_read_aloud(scope: Scope) -> Locator:
    """The value that stands, large on the felt."""
    return scope.locator(".standing .value")


def bid_bar(scope: Scope) -> Locator:
    return scope.locator(".bid")


def bid_scale(scope: Scope) -> Locator:
    return scope.locator(".scale")


# The bid panel's readers: the same names as in `old_surface`, read from the picture's scale, badge and three keys.
_STEP_KEY = ".bid-keys .button-stage"
_LIMIT_KEY = ".bid-keys .button-brass"
_LIMIT_BADGE = ".limit-badge"


def expect_the_reach(scope: Scope, values: list[int]) -> None:
    """The scale holds one value per valid bid, his cards' suit reach lies on green up to the highest of their values,
    a flag stands on each value a suit game reaches, Null's „N“ on 23 and Grand's „G“ on one value, the legend names
    „G“, and no chip and no key for the scale exist."""
    scale = bid_scale(scope)
    expect(scale.get_by_role("button")).to_have_count(len(VALID_BIDS))
    expect(scale.locator(".v.reach b")).to_have_text([str(value) for value in VALID_BIDS if value <= max(values)])
    expect(scale.locator(".suit.grand")).to_have_text("G")
    expect(scale.locator(".v:has(.suit.null) b")).to_have_text("23")
    flagged = {int(text) for text in scale.locator(".v:has(.suit) b").all_inner_texts()}
    assert {*values, 23} <= flagged
    assert len(flagged - {*values, 23}) <= 1
    expect(scope.locator(".bid .legend .suit.grand")).to_have_text("G")
    expect(scope.locator(".bid-chip, .bid-chips")).to_have_count(0)


def open_the_scale(scope: Scope, *, by_keyboard: bool = False) -> None:
    """The scale stands without a tap."""
    expect(bid_scale(scope)).to_be_visible()


def close_the_scale(scope: Scope) -> None:
    """The scale cannot be closed."""
    expect(bid_scale(scope)).to_be_visible()


def _value_on_the_scale(scope: Scope, value: int) -> Locator:
    return bid_scale(scope).get_by_role("button", name=str(value), exact=True)


def set_the_limit_at(scope: Scope, value: int, *, dispatched: bool = False) -> None:
    """A pick of the value on the scale and a tap on „bis“; `dispatched` sends the click events themselves."""
    for key in (_value_on_the_scale(scope, value), scope.locator(_LIMIT_KEY)):
        if dispatched:
            key.dispatch_event("click")
        else:
            key.click()


def limit_take_backs(scope: Scope, value: int) -> list[Locator]:
    """The key that takes the limit at `value` back: „bis“ while it says the limit."""
    return [scope.locator(_LIMIT_KEY).filter(has_text=str(value))]


def expect_the_limit_at(scope: Scope, value: int, *, lit: bool = True) -> None:
    mark = re.compile(r"\bmine\b")
    if lit:
        expect(_value_on_the_scale(scope, value)).to_have_class(mark)
    else:
        expect(_value_on_the_scale(scope, value)).not_to_have_class(mark)


def expect_the_value_gone(scope: Scope, value: int) -> None:
    expect(_value_on_the_scale(scope, value)).to_be_disabled()


def expect_a_limit_shown(scope: Scope) -> None:
    expect(scope.locator(_LIMIT_BADGE)).to_be_visible()


def expect_no_limit_shown(scope: Scope) -> None:
    expect(scope.locator(_LIMIT_BADGE)).to_have_count(0)


def expect_the_limit_value(scope: Scope, value: int) -> None:
    expect(scope.locator(_LIMIT_BADGE)).to_contain_text(re.compile(rf"\b{value}\b"))


def expect_the_limit_mode(scope: Scope, mode: PlanMode) -> None:
    expect(scope.locator(_LIMIT_BADGE)).to_have_attribute("data-mode", mode.value)


def set_the_limit_mode(scope: Scope, mode: PlanMode) -> None:
    """The badge flips the limit between asking and passing above it, so a tap sets the other mode."""
    badge = scope.locator(_LIMIT_BADGE)
    expect(badge).not_to_have_attribute("data-mode", mode.value)
    badge.click()


def expect_the_limit_asked_at(scope: Scope, value: int) -> None:
    """The table asks him above his limit, which the badge says it has reached."""
    expect(scope.locator(f"{_LIMIT_BADGE}.reached")).to_contain_text(re.compile(rf"\b{value}\b"))


def expect_no_limit_key(scope: Scope) -> None:
    """Before a pick the „bis“ key stays in its place, disabled and without a value."""
    key = scope.locator(_LIMIT_KEY)
    expect(key).to_be_disabled()
    expect(key).to_have_text(text(SOURCE_LANGUAGE, "bid.upTo"))


def step_key_says(scope: Scope) -> Locator:
    """The key's own word or number, apart from the small word beside it."""
    return scope.locator(f"{_STEP_KEY} .says")


def expect_nothing_above_the_standing_enabled(scope: Scope) -> None:
    expect(bid_scale(scope).locator(".v.at ~ .v:enabled")).to_have_count(0)


def expect_no_keys_of_the_bar(scope: Scope) -> None:
    """After his fixed limit passed, the badge stands alone: no „Weg“, no scale, no key."""
    expect(scope.get_by_role("button", name=text(SOURCE_LANGUAGE, "bid.pass"), exact=True)).to_have_count(0)
    expect(bid_scale(scope)).to_have_count(0)


def pick_a_value(scope: Scope, value: int) -> None:
    """A tap on the value on the scale, which offers it as the jump."""
    _value_on_the_scale(scope, value).click()


def jump_key(scope: Scope) -> Locator:
    """The blue key off his turn: the picked value said ahead."""
    return scope.locator(_STEP_KEY)


def expect_the_jump_word(scope: Scope, *, jumps: bool) -> None:
    """The small word „Sprung“ stands beside the key's value while that is not the next value."""
    word = scope.locator(f"{_STEP_KEY} small")
    if jumps:
        expect(word).to_have_text(text(SOURCE_LANGUAGE, "bid.jump"))
    else:
        expect(word).to_have_count(0)


def expect_a_jump_shown(scope: Scope, value: int, *, dropped: bool = False) -> None:
    """The badge of the jump that stands, dimmed once it cannot be said."""
    badge = scope.locator(_LIMIT_BADGE)
    expect(badge).to_contain_text(re.compile(rf"\b{value}\b"))
    dropped_word = text(SOURCE_LANGUAGE, "bid.jumpDropped", value=str(value))
    if dropped:
        expect(badge).to_contain_text(dropped_word)
    else:
        expect(badge).not_to_contain_text(dropped_word)


def take_the_jump_back(scope: Scope) -> None:
    scope.locator(_LIMIT_BADGE).click()


# The part of the page every change of the auction happens in.
STAGE = ".stage"
# A JS function giving what the page shows of its auction, as `old_surface.AUCTION_AS_SHOWN` does: the value that
# stands and, by seat, the word in each chair's bubble and whether the chair is out.
AUCTION_AS_SHOWN = """() => JSON.stringify({
    counter: document.querySelector('.standing .value')?.textContent.trim() ?? '',
    chairs: Object.fromEntries([...document.querySelectorAll('.chair[data-seat]')].map((chair) => [
        chair.dataset.seat,
        { says: chair.querySelector('.bubble .said')?.textContent ?? null, out: chair.dataset.out === 'true' },
    ])),
})"""


def plaque(scope: Scope) -> Locator:
    """The plaque with the game and what is said of it."""
    return scope.get_by_role("main", name=TABLE).locator(".summary")


def ramsch_plaque(scope: Scope) -> Locator:
    """The plaque while the table plays a Ramsch, from its stage to its result."""
    return scope.get_by_role("main", name=TABLE).locator(".summary.ramsch")


def header_plaque(scope: Scope) -> Locator:
    """The plaque as the header's badge holds it."""
    return scope.get_by_role("main", name=TABLE).locator(".top .badge .summary")


def own_hand(scope: Scope, language: Language = SOURCE_LANGUAGE) -> Locator:
    """The own hand, a list named in the language the page reads in."""
    return room(scope).get_by_role("list", name=text(language, "play.handName"))


def own_cards(scope: Scope, language: Language = SOURCE_LANGUAGE) -> Locator:
    return own_hand(scope, language).get_by_role("listitem")


def playable_cards(scope: Scope) -> Locator:
    """The keys of the own hand: on turn the cards that may go, off turn every card, which chooses it ahead."""
    return own_hand(scope).get_by_role("button")


def cards_to_play_now(scope: Scope) -> Locator:
    """The cards the table lets the person play now: a card kept off turn is one chosen ahead, which plays no step."""
    return own_hand(scope).locator("li.playable")


def result_card(scope: Scope) -> Locator:
    """The result sheet, a region named by the scene."""
    return scope.get_by_role("main", name=TABLE).get_by_role("region", name=RESULT)


def result_course(scope: Scope) -> Locator:
    """The game's course inside the result sheet, a region named by the scene."""
    return result_card(scope).get_by_role("region", name=text(SOURCE_LANGUAGE, "result.course"), exact=True)


def course_tricks(scope: Scope) -> Locator:
    """The tricks of the result's course in the order played, and the end line of a game that stopped early."""
    return result_course(scope).get_by_role("listitem")


# Stands in a catalog sentence for the value the page fills in.
_GAP = "\n"
ANY_NUMBER = r"\d+"


def sentence_pattern(key: str, field: str, value: str = ".+") -> str:
    """The pattern of the catalog sentence `key` with the pattern `value` where its `field` stands."""
    before, after = text(SOURCE_LANGUAGE, key, **{field: _GAP}).split(_GAP)
    return re.escape(before) + value + re.escape(after)


# A trick's row by its whole name, so an end line a course may close with stays out.
_TRICK_ROW = re.compile(f"^{sentence_pattern('table.sheetTrick', 'number', ANY_NUMBER)}$")


def trick_rows(course: Locator) -> Locator:
    """The rows of the tricks inside a game's course, in the order played, without its end line."""
    return course.get_by_role("listitem", name=_TRICK_ROW)


# Where each part of the card stands inside it; a row's parts inside the row.
RESULT_LINES = {
    ResultLine.HEADING: "h2",
    ResultLine.VALUE: ".value",
    ResultLine.DOUBLING: ".twice",
    ResultLine.EQUATION: ".eq",
    ResultLine.LIST: ".steps",
    ResultLine.GAME: ".game-name",
    ResultLine.SUB: ".game-line",
    ResultLine.MISSED: ".note.missed",
    ResultLine.RAISE: ".note.raise",
    ResultLine.STAMP: ".stamp",
    ResultLine.STAMP_AUTHOR: ".stamp .by",
    ResultLine.DECIDING: ".deciding .dealt",
    ResultLine.SEAL: ".deciding .seal",
    ResultLine.CHIPS: ".chips li",
    ResultLine.EYES: ".eyes",
    ResultLine.EYE_COUNTS: ".counts span",
    ResultLine.ROW: ".gain",
    ResultLine.NAME: ".player-name",
    ResultLine.GAIN: ".amount",
    ResultLine.GONE: ".player-name em",
}


def weiter_key(scope: Scope) -> Locator:
    return result_card(scope).get_by_role("button", name=WEITER, exact=True)


def always_switch(scope: Scope) -> Locator:
    """The „immer weiter“ switch beside the key under the result sheet."""
    return result_card(scope).get_by_role("checkbox", name=ALWAYS, exact=True)


def ready_marks(scope: Scope, seat: int | None = None) -> Locator:
    """The chairs whose name tells that their sitter tapped „Weiter“, or the chair at `seat` when it does."""
    ready = scope.get_by_role("main", name=TABLE).get_by_role("group", name=READY_MARK)
    return ready if seat is None else ready.and_(scope.locator(f"[{SEAT_ATTRIBUTE}='{seat}']"))


def card_faces(scope: Scope | Locator) -> Locator:
    """The card faces on the table, or inside the part of it `scope` names; a game's end leaves none of them unless
    its deciding trick is drawn. The minis of a game's course are the sheet's record, not cards on the table.
    """
    return (scope if isinstance(scope, Locator) else scope.get_by_role("main", name=TABLE)).locator(
        ".card-face:not(.course .card-face)"
    )


def strip_point(card: Locator) -> dict[str, float]:
    """Where a tap or a drag takes hold of a card, from the top left of the card's box.

    The fan turns each card about a point far below it, so the left edge of a card's box holds empty corners at the
    fan's ends; the point lies inside the strip every card of the fan shows, clear of its neighbours, at a share of the
    box that holds at every card size. The box is that of the card's place in the fan, which no moment moves: the card
    in it may still fly, and turn over edge-on, when the point is asked for.
    """
    box = card.locator("xpath=ancestor-or-self::li[1]").bounding_box()
    assert box is not None
    return {"x": box["width"] * 0.3, "y": box["height"] * 0.5}


def card_in_hand(scope: Scope, card: tuple[str, str]) -> Locator:
    """The card of the own hand that shows `card`'s suit and rank."""
    suit, rank = card
    return own_cards(scope).filter(has=scope.locator(f".card-face[data-suit='{suit}'][data-rank='{rank}']"))


def felt_cards(scope: Scope) -> Locator:
    """The cards of the trick on the felt."""
    return scope.get_by_role("main", name=TABLE).get_by_role("list", name=TRICK, exact=True).get_by_role("listitem")


def felt_faces(scope: Scope) -> Locator:
    """The card faces of the trick on the felt."""
    return felt_cards(scope).locator(".card-face")


def pile(scope: Scope, seat: int | None = None) -> Locator:
    """The pile of the chair at `seat`, or every pile; it holds one card per trick."""
    return scope.locator(".pile" if seat is None else f".pile[{SEAT_ATTRIBUTE}='{seat}']")


def pile_tricks(scope: Scope, seat: int | None = None) -> Locator:
    """The tricks the pile of the chair at `seat` holds, or every pile's tricks; one card each."""
    return pile(scope, seat).locator("i")


def request(scope: Scope) -> Locator:
    """The question a chair asked the table, as a plaque on the felt."""
    return scope.get_by_role("main", name=TABLE).locator(".plaque.ask")


def seat_notice(scope: Scope) -> Locator:
    """The sentence the table says about its chairs, over the table's near edge."""
    return scope.locator(".notice")


def fan_spots(scope: Scope) -> Locator:
    """The card fans of the other chairs."""
    return scope.locator(".backs")


def open_hands(scope: Scope | Locator) -> Locator:
    """The open cards a chair shows to everyone."""
    return scope.locator(".open-hand")


def open_cards(scope: Scope | Locator) -> Locator:
    """The cards of the open hands."""
    return open_hands(scope).get_by_role("listitem")


def last_trick_key(scope: Scope) -> Locator:
    """The key that shows the last trick, whether it can be pressed or not."""
    return scope.get_by_role("main", name=TABLE).get_by_role("button", name=LAST_TRICK, exact=True)


def last_trick_way_in(scope: Scope) -> Locator:
    """The key as a way to the last trick: a disabled key counts as none, as today's missing pile does."""
    return scope.get_by_role("main", name=TABLE).get_by_role("button", name=LAST_TRICK, exact=True, disabled=False)


def last_trick_pile(scope: Scope, seat: int | None = None) -> Locator:
    """The rimmed back of the pile at `seat`, or of every pile, which marks the pile that holds the last trick."""
    return pile(scope, seat).locator("i.rimmed")


def game_sign(scope: Scope) -> Locator:
    """The sign of the game in play, behind the trick on the felt; the page hides it from a screen reader."""
    return scope.get_by_role("main", name=TABLE).locator(".trick-sign")


def trick_for_you(scope: Scope) -> Locator:
    """The word on the felt for a trick the viewer takes; the page hides it from a screen reader."""
    return scope.get_by_role("main", name=TABLE).locator(".for-you")


def room_in_motion(scope: Scope) -> Locator:
    """The room, once the page runs a motion set; it names none after the device asked for less."""
    return room(scope).and_(scope.locator("[data-motion]"))


def announcement(scope: Scope) -> Locator:
    """What the table says aloud: the live region of its sentences."""
    return scope.locator(".table-announcement")


# An in-page recorder of the sentences the announcement says: each text it takes after it said none.
RECORD_THE_ANNOUNCEMENT = """() => {
    const region = document.querySelector('.table-announcement');
    window.announced = [];
    let before = '';
    new MutationObserver(() => {
        const now = region.textContent;
        if (now !== '' && now !== before) window.announced.push(now);
        before = now;
    }).observe(region, { childList: true, characterData: true, subtree: true });
}"""


def announced(scope: Page) -> list[str]:
    """The sentences the announcement said since `RECORD_THE_ANNOUNCEMENT` ran, in order."""
    return scope.evaluate("() => window.announced")


def bar_links(scope: Scope) -> Locator:
    """The links of the header at the head of the table page."""
    return scope.get_by_role("main", name=TABLE).locator("header").get_by_role("link")


def status_line(scope: Scope) -> Locator:
    """What a lost line says: the live region of the connection, empty while the line stands."""
    return scope.locator(".table-status")


def series_count(scope: Scope) -> Locator:
    """The list key, whose text is the series' count."""
    return scope.get_by_role("main", name=TABLE).get_by_role("button", name=SERIES_LIST, exact=True)


def bock_chip(scope: Scope) -> Locator:
    """The chip beside the list key, which holds the Bock round's games to come and no other word."""
    return scope.get_by_role("main", name=TABLE).locator(".bock-chip")


def listed_games(scope: Scope) -> Locator:
    """The key of each game of the block, which is the table of the open list."""
    return game_list(scope).get_by_role("table").get_by_role("button")


def block_close_key(scope: Scope) -> Locator:
    """The key in the head of the open list that closes it."""
    return game_list(scope).get_by_role("button", name=text(SOURCE_LANGUAGE, "rules.close"), exact=True)


def sheet_back_key(scope: Scope) -> Locator:
    """The key in the head of a game's sheet that returns to the block."""
    return game_list(scope).get_by_role("button", name=text(SOURCE_LANGUAGE, "table.sheetBack"), exact=True)


def bock_marks(scope: Scope) -> Locator:
    """The marks of the block's games played in a Bock round."""
    return game_list(scope).get_by_role("img", name=text(SOURCE_LANGUAGE, "rules.chipBock"), exact=True)


def sheet_failure(sheet: Locator) -> Locator:
    """The sentence of a sheet the server could not give, which the look shows and the page says aloud."""
    return sheet.get_by_text(text(SOURCE_LANGUAGE, "table.sheetFailed"), exact=True)


def standing_rows(scope: Scope) -> Locator:
    """The rank rows of the closing page's standings."""
    return scope.get_by_role("main", name=TABLE).locator(".series-end .rank")


def standing_name(row: Locator) -> Locator:
    return row.locator(".name")


def standing_note(row: Locator) -> Locator:
    """The note beside a rank's name; the paper draws one only for a player who left."""
    return row.locator("em")


def series_end_keys(scope: Scope) -> Locator:
    """The keys of the closing page: „Neue Serie“ or the wait, and „Aufhören“."""
    return scope.get_by_role("main", name=TABLE).locator(".end-keys").get_by_role("button")


def next_series_line(scope: Scope) -> Locator:
    """The line on the closing page's paper that tells what the next series begins with."""
    return scope.get_by_role("main", name=TABLE).locator(".series-end .nextline")


def closed_ranks(scope: Scope) -> Locator:
    """The ranks of the ended table's plate, one per seat."""
    return scope.get_by_role("main", name=TABLE).locator(".end-card .rank")


def closed_games(scope: Scope) -> Locator:
    """The key of each game on the ended table's block, in the order played."""
    return scope.get_by_role("main", name=TABLE).get_by_role("table").get_by_role("button")


def newest_closed_game(scope: Scope) -> Locator:
    """The key of the newest game, which the block writes last."""
    return closed_games(scope).last


def list_failure(scope: Scope | Locator) -> Locator:
    """The sentence under a block's head that says its games could not be read; the page says it aloud once."""
    return scope.locator(".block-note")


# Where each part of the own hand, of the trick, of the early ends and of the series stands in the look.
READERS: Mapping[Reader, Callable[..., Any]] = {
    PLAQUE: plaque,
    OWN_HAND: own_hand,
    OWN_CARDS: own_cards,
    STRIP_POINT: strip_point,
    PLAYABLE_CARDS: playable_cards,
    CARDS_TO_PLAY_NOW: cards_to_play_now,
    CARD_IN_HAND: card_in_hand,
    CARDS_DRAWN: cards_drawn,
    CARD_FACES: card_faces,
    FELT_CARDS: felt_cards,
    FELT_FACES: felt_faces,
    PILES: pile,
    PILE_TRICKS: pile_tricks,
    ROOM_IN_MOTION: room_in_motion,
    LAST_TRICK_KEY: last_trick_way_in,
    LAST_TRICK_PILE: last_trick_pile,
    FAN_SPOTS: fan_spots,
    OPEN_HANDS: open_hands,
    OPEN_HAND_CARDS: open_cards,
    REQUEST: request,
    SEAT_NOTICE: seat_notice,
    COUNT_KEY: series_count,
    BOCK_CHIP: bock_chip,
    GAME_LIST: game_list,
    LISTED_GAMES: listed_games,
    GAME_SHEET: game_sheet,
    SKAT_PAIRS: sheet_skat_pairs,
    TAKER_DOTS: sheet_taker_dots,
    TRICK_COUNT: sheet_trick_count,
    SHEET_FAILURE: sheet_failure,
    STANDING_ROWS: standing_rows,
    STANDING_PLACE: standing_place,
    STANDING_NAME: standing_name,
    STANDING_NOTE: standing_note,
    STANDING_TOTAL: standing_total,
    STANDING_AI_MARK: standing_ai_mark,
    SERIES_END_KEYS: series_end_keys,
    NEXT_SERIES_LINE: next_series_line,
    CLOSED_RANKS: closed_ranks,
    CLOSED_GAMES: closed_games,
    NEWEST_CLOSED_GAME: newest_closed_game,
    LIST_FAILURE: list_failure,
    AGENTS_PANEL: agents_panel,
    TILE_BOXES: tile_boxes,
    WATCH_THE_HOLES: watch_the_holes,
    HOLES_CLOSED: holes_closed,
}


OUTERMOST_CARD_IN_VIEW = 0.7


def expect_the_own_chair_the_hand_and_the_waited_key_in_the_viewport(
    scope: Scope, waited_key: Locator, *, waited_key_in_view: float = 1
) -> None:
    """The own chair, the hand, the waited key and most of each outermost card lie inside the screen.

    A hand shows the top of its cards over the screen's foot, so a card is never whole in view: a waited key
    that is a card of the hand passes `OUTERMOST_CARD_IN_VIEW` as its share.
    """
    expect(own_chair(scope)).to_be_in_viewport(ratio=1)
    expect(own_hand(scope)).to_be_in_viewport(ratio=1)
    expect(own_cards(scope).first).to_be_in_viewport(ratio=OUTERMOST_CARD_IN_VIEW)
    expect(own_cards(scope).last).to_be_in_viewport(ratio=OUTERMOST_CARD_IN_VIEW)
    expect(waited_key).to_be_in_viewport(ratio=waited_key_in_view)
    expect_the_own_chair_in_view(scope)
