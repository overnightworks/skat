"""Today's table surface as the end-to-end helpers read it.

The helpers of this package reach the table page's markup (its selectors, classes, attributes and structure) only
through this module, and find controls by role and name directly; only `boxes`, `motion` and the paint half of `style`
stand outside this rule. A function gives the part of the page a helper acts on, or runs the script that names markup.
A constant is a selector or an in-page reader for a helper's script that takes one, and a selector for a test module
that locates by it.
"""

from typing import TYPE_CHECKING, Any

from playwright.sync_api import expect

from skat.table.records import PlanMode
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
    TRICK_COUNT,
    Reader,
    ResultLine,
    cards_drawn,
    game_list,
    game_sheet,
    sheet_skat_pairs,
    sheet_taker_dots,
    sheet_trick_count,
)
from tests.e2e.support.standing_row import standing_ai_mark, standing_place, standing_total

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from playwright.sync_api import Locator, Page

    from tests.e2e.support.looks import Scope


CHAIR = ".chair"
TURN_CHAIR = ".chair.turn"
OPEN_CARDS = ".open"
PILE = ".pile"
SEAT_NOTICE_SELECTOR = ".notice.seat"
PASS_MARK = ".mark.pass"
PUSH_BUBBLE = ".chair .bubble.word"
WATCHERS = ".watchers span"
TRICK = text(SOURCE_LANGUAGE, "play.trick")
LAST_TRICK = text(SOURCE_LANGUAGE, "play.lastTrick")


def _chair_of(seat: int) -> str:
    return f"{CHAIR}[{SEAT_ATTRIBUTE}='{seat}']"


def chairs(scope: Scope) -> Locator:
    return scope.locator(CHAIR)


def chair(scope: Scope, seat: int) -> Locator:
    return scope.locator(_chair_of(seat))


def in_chair(scope: Scope, seat: int, selector: str) -> Locator:
    """What `selector` finds inside the chair of `seat`."""
    return scope.locator(f"{_chair_of(seat)} {selector}")


def plate(scope: Scope, seat: int) -> Locator:
    return in_chair(scope, seat, ".plate")


def agent_mark(scope: Scope, seat: int) -> Locator:
    """The mark on the plate of the chair at `seat` that tells an agent holds it."""
    return plate(scope, seat).locator(".ai-mark")


def own_chair(scope: Scope) -> Locator:
    return scope.locator(".chair.mine")


def turn_chair(scope: Scope) -> Locator:
    return scope.locator(TURN_CHAIR)


def expect_the_turn_at_the_own_chair(scope: Scope) -> None:
    expect(own_turn_chair(scope)).to_be_visible()


def expect_the_own_chair_off_turn(scope: Scope) -> None:
    expect(own_turn_chair(scope)).to_have_count(0)


def position_marks(scope: Scope) -> Locator:
    return scope.locator(".mark.pos")


def own_turn_chair(scope: Scope) -> Locator:
    return scope.locator(".chair.mine.turn")


def chairs_out(scope: Scope) -> Locator:
    """The chairs that are out of the auction."""
    return scope.locator(f"{CHAIR}.out")


def pass_marks(scope: Scope, seat: int | None = None) -> Locator:
    """A chair's pass mark, or every chair's: its word cannot find it, the chair's bubble says „Weg“ too."""
    return scope.locator(PASS_MARK) if seat is None else in_chair(scope, seat, PASS_MARK)


def expect_the_pass_said(scope: Scope, seat: int) -> None:
    """The chair at `seat` says „Weg“ in its pass mark."""
    expect(pass_marks(scope, seat)).to_contain_text(text(SOURCE_LANGUAGE, "bid.pass"))


def bubbles(scope: Scope, seat: int) -> Locator:
    return in_chair(scope, seat, ".bubble")


def words_said(scope: Scope, seat: int | None = None) -> Locator:
    """The auction word a chair says in its bubble, or every chair's."""
    return scope.locator(".bubble .said") if seat is None else in_chair(scope, seat, ".bubble .said")


def count_tags(scope: Scope | Locator) -> Locator:
    return scope.locator(".count-tag")


def dealer_marks(scope: Scope | Locator) -> Locator:
    """The marks that name a chair as the one that gives."""
    return scope.get_by_title(text(SOURCE_LANGUAGE, "table.dealer"), exact=True)


def waits_marks(scope: Scope | Locator) -> Locator:
    """The marks that say a chair waits for the viewer."""
    return scope.get_by_title(text(SOURCE_LANGUAGE, "table.waitsForYou"), exact=True)


def push_bubbles(scope: Scope) -> Locator:
    return scope.locator(PUSH_BUBBLE)


def watchers(scope: Scope) -> Locator:
    return scope.locator(WATCHERS)


# The tiles of the occupied chairs in seat order, as the call is told about them.
_OCCUPIED_TILE_BOXES = """chairs => chairs
    .filter((chair) => chair.querySelector(".tile:not(.empty, .free)"))
    .sort((first, second) => first.dataset.seat - second.dataset.seat)
    .map((chair) => {
        const rect = chair.querySelector(".tile").getBoundingClientRect();
        return { x: rect.x, y: rect.y, w: rect.width, h: rect.height };
    })"""
# Keeps on window.closedHoles the seat of each chair that stops being see-through, from now on.
_WATCHING_THE_HOLES = """() => {
    window.closedHoles = [];
    new MutationObserver((records) => {
        for (const { target } of records) {
            if (!target.hasAttribute("data-see-through")) closedHoles.push(Number(target.dataset.seat));
        }
    }).observe(document.querySelector(".room"), {
        subtree: true, attributes: true, attributeFilter: ["data-see-through"],
    });
}"""


def occupied_tile_boxes(scope: Scope) -> list[dict[str, float]]:
    """The box of each occupied chair's tile, in seat order."""
    boxes: list[dict[str, float]] = chairs(scope).evaluate_all(_OCCUPIED_TILE_BOXES)
    return boxes


def watch_the_holes(scope: Scope) -> None:
    """From now on the page records on `window.closedHoles` each chair whose hole stops being see-through."""
    scope.locator("body").evaluate(_WATCHING_THE_HOLES)


def holes_closed(scope: Scope) -> list[int]:
    """The seats of the chairs that stopped being see-through since `watch_the_holes`."""
    seats: list[int] = scope.locator("body").evaluate("() => closedHoles")
    return seats


FELT_FACE = ".trick .laid .face"
SKAT_CARD = ".skat-card"
# The fan shows each card's left strip, and the next card covers its middle, where a plain click lands. A touch within
# a few pixels of a card's edge reaches the neighbouring card although the point lies on the aimed one, so a tap
# aims at the strip's middle, where a finger lands too.
INSIDE_THE_VISIBLE_STRIP = {"x": 15, "y": 40}


def strip_point(_card: Locator) -> dict[str, float]:
    """Where a tap or a drag takes hold of a card, from the top left of the card's box."""
    return INSIDE_THE_VISIBLE_STRIP


def skat_cards(scope: Scope) -> Locator:
    return scope.locator(SKAT_CARD)


def plaque(scope: Scope) -> Locator:
    """The plaque with the game and what is said of it."""
    return scope.locator(".plaque")


def own_hand(scope: Scope) -> Locator:
    return scope.locator(".own-hand")


def own_cards(scope: Scope) -> Locator:
    return own_hand(scope).locator(".card")


def playable_cards(scope: Scope) -> Locator:
    return scope.locator(".own-hand .card.ok")


def cards_to_play_now(scope: Scope) -> Locator:
    return scope.locator(".own-hand .card.ok")


def card_faces(scope: Scope | Locator) -> Locator:
    return scope.locator(".card-face")


def card_in_hand(scope: Scope, card: tuple[str, str]) -> Locator:
    """The card of the own hand that shows `card`'s suit and rank; its button's name says neither."""
    suit, rank = card
    named = scope.locator(f"[data-suit='{suit}'][data-rank='{rank}']")
    return own_cards(scope).filter(has=card_faces(scope).and_(named))


def felt_cards(scope: Scope) -> Locator:
    """The cards of the trick on the felt."""
    return scope.get_by_role("list", name=TRICK, exact=True).get_by_role("listitem")


def pile(scope: Scope, seat: int | None = None) -> Locator:
    """The pile of the chair at `seat`, or every pile; it holds one card per trick."""
    return scope.locator(PILE if seat is None else f"{PILE}[{SEAT_ATTRIBUTE}='{seat}']")


def pile_tricks(scope: Scope, seat: int | None = None) -> Locator:
    """The tricks the pile of the chair at `seat` holds, or every pile's tricks; one card each."""
    return pile(scope, seat).locator(".card")


def room_in_motion(scope: Scope) -> Locator:
    """The room, once the page runs a motion set; it names none after the device asked for less."""
    return scope.locator(f"{ROOM}[data-motion]")


def last_trick_key(scope: Scope) -> Locator:
    """The rimmed pile of the last trick, which is today's key: a tap on it shows the trick again."""
    return scope.get_by_role("button", name=LAST_TRICK, exact=True)


def last_trick_pile(scope: Scope, seat: int | None = None) -> Locator:
    """The pile that holds the last trick, inside the chair of `seat` when it is given."""
    return last_trick_key(scope if seat is None else chair(scope, seat))


def open_hands(scope: Scope | Locator) -> Locator:
    """The open cards a chair shows to everyone."""
    return scope.locator(OPEN_CARDS)


def open_cards(scope: Scope | Locator) -> Locator:
    return open_hands(scope).locator(".card")


def felt_faces(scope: Scope) -> Locator:
    """The card faces of the trick on the felt."""
    return scope.locator(FELT_FACE)


def requests(scope: Scope) -> Locator:
    return scope.locator(".plaque.ask")


def seat_notice(scope: Scope) -> Locator:
    return scope.locator(SEAT_NOTICE_SELECTOR)


def fan_spots(scope: Scope) -> Locator:
    return scope.locator(".fan-spot")


BID_BAR = ".bid"
BID_STEP_KEY = ".bid-keys .button-stage"
BID_LIMIT_KEY = ".bid-keys .button-brass"
BID_PASS_KEY = ".bid-chips .button-glass"
BID_CHIPS = ".bid-chip:not(.more)"
BID_MORE_CHIP = ".bid-chip.more"
BID_SCALE = ".scale"
BID_LIMIT_VALUE = ".bid-line .bis b"
# The part of the page every change of the auction happens in.
STAGE = ".stage"
# A JS function giving what the page shows of its auction, as text two moments compare by: the digits on the counter's
# drums and, by seat, the word in each chair's bubble and whether the chair is out. Names are left out, since each seat
# reads its own as „Du“.
AUCTION_AS_SHOWN = """() => JSON.stringify({
    counter: [...document.querySelectorAll('.counter .drum')].map((drum) => drum.textContent.trim()).join(''),
    chairs: Object.fromEntries([...document.querySelectorAll('.chair[data-seat]')].map((chair) => [
        chair.dataset.seat,
        { says: chair.querySelector('.bubble .said')?.textContent ?? null, out: chair.classList.contains('out') },
    ])),
})"""


def bid_bar(scope: Scope) -> Locator:
    return scope.locator(BID_BAR)


def bid_scale(scope: Scope) -> Locator:
    return scope.locator(BID_SCALE)


# What the bid bar's tests read of the bar, which the new look draws as a scale, a badge and three keys: each function
# is read once by name, and `lampe` has the same names for the picture's part.
_ALL_VALUES = text(SOURCE_LANGUAGE, "bid.allValues")
_CLEAR_LIMIT = text(SOURCE_LANGUAGE, "bid.clearLimit")
_ASKED = text(SOURCE_LANGUAGE, "bid.asked")
_UP_TO = text(SOURCE_LANGUAGE, "bid.upTo")
_MODE_NAMES = {PlanMode.ASK: text(SOURCE_LANGUAGE, "bid.ask"), PlanMode.FIXED: text(SOURCE_LANGUAGE, "bid.fixed")}


def bid_chip(scope: Scope, value: int) -> Locator:
    return scope.locator(".bid-chips").get_by_role("button", name=f"{_UP_TO} {value}", exact=True)


def _scale_key(scope: Scope) -> Locator:
    return scope.get_by_role("button", name=_ALL_VALUES, exact=True)


def expect_the_reach(scope: Scope, values: list[int]) -> None:
    """The bar offers the values his cards reach as chips, and a key that opens the scale."""
    expect(scope.locator(BID_CHIPS)).to_have_text([str(value) for value in values])
    expect(scope.locator(BID_MORE_CHIP)).to_be_visible()


def open_the_scale(scope: Scope, *, by_keyboard: bool = False) -> None:
    key = _scale_key(scope)
    if by_keyboard:
        key.press("Enter")
    else:
        key.click()
    expect(key).to_have_attribute("aria-expanded", "true")


def close_the_scale(scope: Scope) -> None:
    _scale_key(scope).click()
    expect(bid_scale(scope)).to_have_count(0)


def set_the_limit_at(scope: Scope, value: int, *, dispatched: bool = False) -> None:
    """One tap on the chip of `value`; `dispatched` sends the click event itself, where pointers are held off."""
    chip = bid_chip(scope, value)
    if dispatched:
        chip.dispatch_event("click")
    else:
        chip.click()


def limit_take_backs(scope: Scope, value: int) -> list[Locator]:
    """The keys that take the limit at `value` back: its lit chip and the cross."""
    return [bid_chip(scope, value), scope.get_by_role("button", name=_CLEAR_LIMIT)]


def expect_the_limit_at(scope: Scope, value: int, *, lit: bool = True) -> None:
    expect(bid_chip(scope, value)).to_have_attribute("aria-pressed", "true" if lit else "false")


def expect_the_value_gone(scope: Scope, value: int) -> None:
    expect(bid_chip(scope, value)).to_be_disabled()


def expect_a_limit_shown(scope: Scope) -> None:
    expect(scope.get_by_role("button", name=_CLEAR_LIMIT)).to_be_visible()


def expect_no_limit_shown(scope: Scope) -> None:
    expect(scope.locator(BID_LIMIT_VALUE)).to_have_count(0)


def expect_the_limit_value(scope: Scope, value: int) -> None:
    expect(scope.locator(BID_LIMIT_VALUE)).to_have_text(str(value))


def expect_the_limit_mode(scope: Scope, mode: PlanMode) -> None:
    expect(scope.get_by_role("button", name=_MODE_NAMES[mode], exact=True)).to_have_attribute("aria-pressed", "true")


def set_the_limit_mode(scope: Scope, mode: PlanMode) -> None:
    scope.get_by_role("button", name=_MODE_NAMES[mode], exact=True).click()


def expect_the_limit_asked_at(scope: Scope, value: int) -> None:
    """The table asks him above his limit, which its sentence names."""
    expect(scope.get_by_text(_ASKED)).to_contain_text(str(value))


def expect_no_limit_key(scope: Scope) -> None:
    expect(scope.locator(BID_LIMIT_KEY)).to_have_count(0)


def step_key_says(scope: Scope) -> Locator:
    """The part of the step key that holds its word or number."""
    return scope.locator(BID_STEP_KEY)


def expect_nothing_above_the_standing_enabled(scope: Scope) -> None:
    expect(scope.locator(f"{BID_CHIPS}:enabled")).to_have_count(0)


def expect_no_keys_of_the_bar(scope: Scope) -> None:
    """After his fixed limit passed, only the limit stands: no „Weg“, no chip, no key for the scale."""
    expect(scope.locator(f"{BID_PASS_KEY}, {BID_CHIPS}, {BID_MORE_CHIP}")).to_have_count(0)


def counter_word(scope: Scope) -> Locator:
    return scope.locator(".counter .word")


def standing_bid_read_aloud(scope: Scope) -> Locator:
    """The standing bid as the counter reads it out."""
    return scope.locator(".counter .sr-only")


ACTIONS = ".actions"


def note(scope: Scope) -> Locator:
    return scope.locator(".note")


def announcement(scope: Scope) -> Locator:
    """What the table says aloud: the one status of the page that is not hidden."""
    return scope.get_by_role("status")


def status_line(scope: Scope) -> Locator:
    """What a lost line says: the reconnecting line, hidden while the line stands."""
    return scope.locator(".reconnect")


def bar_links(scope: Scope) -> Locator:
    """The links of the bar at the head of the table page."""
    return scope.get_by_role("banner").get_by_role("link")


def failed_load(scope: Scope) -> Locator:
    """What a table that could not be loaded says: the page's one alert."""
    return scope.get_by_role("alert")


RAMSCH_PLAQUE = ".plaque.ramsch"


def ramsch_plaque(scope: Scope) -> Locator:
    return scope.locator(RAMSCH_PLAQUE)


RESULT_CARD = ".result"
# Where each part of the card stands inside it; a row's parts inside the row.
RESULT_LINES = {
    ResultLine.HEADING: "h3",
    ResultLine.VALUE: ".value",
    ResultLine.DOUBLING: ".x2",
    ResultLine.EQUATION: ".eq",
    ResultLine.LIST: ".list",
    ResultLine.GAME: ".sub .game",
    ResultLine.SUB: ".sub",
    ResultLine.MISSED: ".miss.missed",
    ResultLine.RAISE: ".miss:not(.missed)",
    ResultLine.STAMP: ".stamp",
    ResultLine.STAMP_AUTHOR: ".stamp .by",
    ResultLine.DECIDING: ".deciding-card",
    ResultLine.SEAL: ".deciding-card .seal",
    ResultLine.CHIPS: "[role='listitem']",
    ResultLine.EYES: ".points",
    ResultLine.EYE_COUNTS: ".list span",
    ResultLine.ROW: ".reck",
    ResultLine.NAME: ".nm",
    ResultLine.GAIN: ".dl",
    ResultLine.GONE: ".nm em",
}
SERIES_COUNT = ".series-count"


def result_card(scope: Scope) -> Locator:
    return scope.locator(RESULT_CARD)


def result_stamp(scope: Scope) -> Locator:
    return result_card(scope).locator(RESULT_LINES[ResultLine.STAMP])


def result_stamp_author(scope: Scope) -> Locator:
    return result_stamp(scope).locator(".by")


def reckoning_tiles(scope: Scope) -> Locator:
    return result_card(scope).locator(RESULT_LINES[ResultLine.ROW])


def reckoning_names(scope: Scope) -> Locator:
    return result_card(scope).locator(RESULT_LINES[ResultLine.NAME])


def reckoning_name(scope: Scope, seat: int) -> Locator:
    return result_card(scope).locator(
        f"{RESULT_LINES[ResultLine.ROW]}[{SEAT_ATTRIBUTE}='{seat}'] {RESULT_LINES[ResultLine.NAME]}"
    )


def gone_note(scope: Scope, seat: int) -> Locator:
    """The note in the seat's reckoning name that its person left the series."""
    return reckoning_name(scope, seat).locator("em")


def series_count(scope: Scope) -> Locator:
    return scope.locator(SERIES_COUNT)


WEITER = text(SOURCE_LANGUAGE, "table.weiter")
READY_MARK = text(SOURCE_LANGUAGE, "table.readyMark")
STANDING = ".result.standing"


def weiter_key(scope: Scope) -> Locator:
    return scope.get_by_role("button", name=WEITER, exact=True)


def ready_marks(scope: Scope, seat: int | None = None) -> Locator:
    """The „Weiter getippt“ mark of the chair at `seat`, or of every chair."""
    where = chairs(scope) if seat is None else chair(scope, seat)
    return where.get_by_title(READY_MARK, exact=True)


def listed_games(scope: Scope) -> Locator:
    """The key of each game of the open list."""
    return game_list(scope).get_by_role("listitem").get_by_role("button")


def bock_chip(scope: Scope) -> Locator:
    """The Bock round's games to come stand on the rules key, which holds no other chip."""
    return scope.get_by_role("button", name=text(SOURCE_LANGUAGE, "rules.button"), exact=True)


def next_series_line(scope: Scope) -> Locator:
    """The line under the standings that tells what the next series begins with."""
    return scope.locator(f"{STANDING} .nextline")


def series_end_keys(scope: Scope) -> Locator:
    """The keys of the bar at the series' end: „Neue Serie“ or the wait, and „Aufhören“."""
    return scope.locator(ACTIONS).get_by_role("button")


def closed_ranks(scope: Scope) -> Locator:
    """The rows of an ended table's standings, one per seat; a row of the games is a button."""
    return scope.get_by_role("listitem").filter(has_not=scope.get_by_role("button"))


def closed_games(scope: Scope) -> Locator:
    """The key of each game an ended table lists, the newest first."""
    return scope.get_by_role("listitem").get_by_role("button")


def newest_closed_game(scope: Scope) -> Locator:
    """The key of the newest game, which today's list puts on top."""
    return closed_games(scope).first


def list_failure(scope: Scope | Locator) -> Locator:
    """The sentence of a list of games the server could not give."""
    return scope.get_by_role("alert")


def standing_rows(scope: Scope) -> Locator:
    """The standings' rank rows."""
    return scope.locator(f"{STANDING} .rank")


def standing_name(row: Locator) -> Locator:
    return row.locator("b")


def standing_note(row: Locator) -> Locator:
    return row.locator("small")


def sheet_failure(sheet: Locator) -> Locator:
    """The sentence of a sheet the server could not give."""
    return sheet.get_by_role("alert")


MENU_KEY = ".menu-key"
TABLE_MENU = ".anchored-panel:has(.table-menu)"
GIVE_UP_ROW = ".row.give-up"
SHORTEN_ROW = ".row.shorten"
PLAY_OPEN_ROW = ".row.play-open"
AGENTS_PANEL_SELECTOR = ".anchored-panel:has(.agents-list)"
ACCOUNT_PANEL = ".anchored-panel:has(nav.legal)"


def menu_key(scope: Scope) -> Locator:
    return scope.locator(MENU_KEY)


def table_menu(scope: Scope) -> Locator:
    return scope.locator(TABLE_MENU)


def agents_panel(scope: Scope) -> Locator:
    return scope.locator(AGENTS_PANEL_SELECTOR)


def account_panel(scope: Scope) -> Locator:
    return scope.locator(ACCOUNT_PANEL)


ROOM = ".room"
# The cocktail and the shell lie under everything the people at the table read and touch: no sampled point of a card,
# tag, key, chair, plaque, counter or the result is painted by one of them (their pointer events are switched on so the
# page can say what it paints there), no key of the bid bar paints the middle of one of them, and the page gains no
# sideways scroll from the rim round the felt. A chair's stool is drawn behind its chair and the cards, as the scenes
# draw it, and covers nothing.
_FURNITURE_CLEAR = """() => {
    const all = (selector) => [...document.querySelectorAll(selector)];
    const decor = all('.decor');
    for (const element of decor) element.style.pointerEvents = 'auto';
    const covered = all(
        '.own-hand .card, .chair .fan, .chair .tile, .chair .plate, .chair .coaster, .trick .face, .trick .tag, '
        + '.actions > *, .plaque, .counter, .duel, .result, .skat-card, .ladder, .bid-keys > *, .bid-chips > *, '
        + '.bid-line > *'
    ).flatMap((element) => {
        const box = element.getBoundingClientRect();
        const points = [0.1, 0.5, 0.9].flatMap((across) =>
            [0.1, 0.5, 0.9].map((down) => [box.left + box.width * across, box.top + box.height * down])
        );
        return points
            .map(([x, y]) => document.elementFromPoint(x, y)?.closest('.decor'))
            .filter((found) => found)
            .map((found) => `${found.classList[1]} covers ${element.className}`);
    });
    for (const element of decor) {
        const box = element.getBoundingClientRect();
        const above = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
        if (above?.closest('.bid-keys > *, .bid-chips > *, .bid-line > *, .scale'))
            covered.push(`the bid bar hides the ${element.classList[1]}`);
    }
    for (const element of decor) element.style.pointerEvents = '';
    if (document.documentElement.scrollWidth > window.innerWidth) covered.push('the page scrolls sideways');
    return [...new Set(covered)];
}"""


def room(scope: Scope) -> Locator:
    return scope.locator(ROOM)


def expect_the_style(scope: Scope, style: str) -> None:
    expect(room(scope)).to_have_attribute("data-style", style)


def style_tile(scope: Scope, style: str) -> Locator:
    return scope.locator(f".style-tile.style-{style}")


def furniture(scope: Scope) -> Locator:
    return scope.locator(".decor")


def furniture_in_the_way(page: Page) -> list[str]:
    """What the style's furniture covers and what hides it, as `_FURNITURE_CLEAR` reads it; nothing when it is clear."""
    return page.evaluate(_FURNITURE_CLEAR)


# Where each part of the own hand, of the trick, of the early ends and of the series stands on today's surface.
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
    OPEN_HANDS: open_hands,
    OPEN_HAND_CARDS: open_cards,
    FAN_SPOTS: fan_spots,
    REQUEST: requests,
    SEAT_NOTICE: seat_notice,
    FELT_CARDS: felt_cards,
    FELT_FACES: felt_faces,
    PILES: pile,
    PILE_TRICKS: pile_tricks,
    ROOM_IN_MOTION: room_in_motion,
    LAST_TRICK_KEY: last_trick_key,
    LAST_TRICK_PILE: last_trick_pile,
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
}
