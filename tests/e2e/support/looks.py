"""The look each page shows the table on, the regions a look draws, and the dispatch that reads a page on its own look.

A support helper that reads the table keeps one name and signature for every look: it hands the page and the readers
of its region, one per look that draws it, to `on_its_look`, which picks the page's own. A page's look is the one
`open_person` recorded for its browser context, never the look a test runs on, so a test may hold pages of both.
"""

import json
from dataclasses import dataclass
from enum import StrEnum
from string import Template
from typing import TYPE_CHECKING
from weakref import WeakKeyDictionary

from playwright.sync_api import Locator, Page

from skat.web.words import SOURCE_LANGUAGE, text

if TYPE_CHECKING:
    from collections.abc import Mapping

    from playwright.sync_api import BrowserContext, FrameLocator

type Scope = Page | FrameLocator

# The attribute every look's chair carries its seat in.
SEAT_ATTRIBUTE = "data-seat"

# The key the player's choice is kept under in the browser, which the privacy notice names, and the field of that record
# that holds the device's switch to the look under construction.
SETTINGS_KEY = "skat.settings"
NEW_LOOK_SWITCH_FIELD = "newLook"


class Look(StrEnum):
    """A surface a page shows the table on: today's, or a look that draws the whole table, named by its id."""

    TODAY = "today"
    LAMPE = "lampe"


class Family(StrEnum):
    """A region of the table surface: the part one slice draws on a look, with the readers that read it there.

    `OFF_TABLE` is drawn by no look: a module that needs it shows no table and runs once, without a look.
    `CALL` is the call's frame: the greeting and the chairs' boxes and see-through holes, which both looks draw.
    `CALL_PAGE` is what the framed page itself shows of the call: its header, menu and fit, which both looks draw.
    `CALL_WINDOWS` is the upright window a call's video lies in at each chair, with nothing of Skat in it: only lampe.
    `CALL_BAR` is the framed page's own bar, which the call's greeting takes away; only today's surface draws it.
    `RULE_CHIPS` is the rule chips of today's bar, which no look under construction draws.
    `BID_CHIPS` is today's row of bid chips, which no look under construction draws.
    `STYLE` is the table's style chooser and the furniture a style stands on its felt, which a tap sounds; only
    today's surface draws them until the new look has variants.
    `THROWN` is the tray of emotes and a throw from it: drawn on the felt, told and played on every page.
    `REACTIONS` is what stands at a chair of them: its coaster with its person's total, the nudge's bell and its
    cowbell, and the slam of the Kontra and Re stamp.
    `STAMP_LEAVES` is today's stamp of a word, which leaves the felt after its moment; lampe's stands at its chair.
    `TODAYS_RESULT_CARD` is today's result card as a module reads it through the old surface's own readers.
    `RUNGS` and `GAME_ROW` are the two ways to declare: only today's surface draws the rungs, only lampe the row.
    `CARD_AHEAD` is a card chosen before the turn: only lampe draws it.
    `JUMP_AHEAD` is a value chosen before the turn that is said at once as the next bid: only lampe draws it.
    `SKAT_TAG` is the tag on the cards the declarer took from the skat, until two lie back: only lampe draws it.
    `THINKS_CHIP` is the presumed „denkt“ at an agent's chair in the Ramsch's stage, which only today's surface draws.
    `SERIES` is the series' count, the Bock round's games to come, the list of games and a game's sheet; `SERIES_END`
    the standings, the series' end and the next series' sheet. `NEWEST_FIRST` is today's list, which puts the newest
    game on top; lampe's block writes the games in the order played.
    """

    CHAIRS = "chairs"
    SEATS = "seats"
    AUCTION = "auction"
    DEAL = "deal"
    DECISION = "decision"
    DECLARING = "declaring"
    PUSH = "Ramsch push"
    THINKS_CHIP = "presumed thinking chip at an agent's chair in the Ramsch's stage"
    RUNGS = "today's declaring: Hand's levels before the game, one level at a time, the Null ouvert tile"
    GAME_ROW = "one row of games with the chosen game's levels"
    HAND = "hand"
    TRICK = "trick"
    LAST_TRICK = "last trick"
    CARD_AHEAD = "card ahead"
    JUMP_AHEAD = "jump ahead"
    SKAT_TAG = "the tag on the cards taken from the skat"
    KONTRA = "Kontra and Re"
    EARLY_END = "early ends and open cards"
    RULE_CHIPS = "rule chips"
    BID_CHIPS = "bid chips"
    RESULT = "result"
    SERIES = "series"
    SERIES_END = "series end"
    NEWEST_FIRST = "the list of games names the newest game first"
    REACTIONS = "reactions"
    STAMP_LEAVES = "today's stamp of a word, which leaves the felt after its moment"
    TODAYS_RESULT_CARD = "today's result card, read through the old surface's readers"
    THROWN = "thrown emotes"
    CALL = "call"
    CALL_PAGE = "the framed page's header, menu and fit"
    CALL_WINDOWS = "the windows a call's video lies in, one at each chair"
    CALL_BAR = "the bar the call's greeting takes away"
    FRAME = "frame"
    SETTINGS = "settings"
    STYLE = "the table's style chooser"
    AGENTS = "agents"
    PAGE_STATES = "page states"
    OFF_TABLE = "off-table"


class ResultLine(StrEnum):
    """A part of the result card a test reads, which each look names by a selector inside its card.

    A row's parts (`NAME`, `GAIN`, `GONE`) are selectors inside the row `ROW` names.
    """

    HEADING = "heading"
    VALUE = "value"
    DOUBLING = "doubling"
    EQUATION = "equation"
    LIST = "list line"
    GAME = "game line"
    SUB = "game line with its stamp"
    MISSED = "missed announcement"
    RAISE = "raise"
    STAMP = "stamp"
    STAMP_AUTHOR = "stamp author"
    DECIDING = "deciding trick card"
    SEAL = "seal on the deciding trick"
    CHIPS = "chips"
    EYES = "eyes"
    EYE_COUNTS = "eye counts"
    ROW = "seat row"
    NAME = "seat name"
    GAIN = "seat gain"
    GONE = "gone note"


@dataclass(frozen=True)
class Reader:
    """A part of the table a test reads, in the region `family` that draws it.

    Each look names where the part stands as data, in `old_surface.READERS` and `lampe.READERS`, and `hands.read`
    picks the page's own.
    """

    family: Family
    part: str


PLAQUE = Reader(Family.HAND, "plaque")
OWN_HAND = Reader(Family.HAND, "own hand")
OWN_CARDS = Reader(Family.HAND, "own cards")
STRIP_POINT = Reader(Family.HAND, "the point inside a card's visible strip")
PLAYABLE_CARDS = Reader(Family.HAND, "playable cards")
CARDS_TO_PLAY_NOW = Reader(
    Family.HAND, "the cards the table lets the person play now, none while she waits or chooses ahead"
)
CARD_IN_HAND = Reader(Family.HAND, "a card of the own hand by suit and rank")
CARDS_DRAWN = Reader(Family.HAND, "the suit and rank of each face drawn")
CARD_FACES = Reader(Family.HAND, "card faces")
FAN_SPOTS = Reader(Family.HAND, "card fans of the other chairs")
OPEN_HANDS = Reader(Family.EARLY_END, "open hands")
OPEN_HAND_CARDS = Reader(Family.EARLY_END, "open cards")
REQUEST = Reader(Family.EARLY_END, "request")
SEAT_NOTICE = Reader(Family.SEATS, "seat notice")
FELT_CARDS = Reader(Family.TRICK, "cards of the trick")
FELT_FACES = Reader(Family.TRICK, "faces of the trick")
PILES = Reader(Family.TRICK, "pile")
PILE_TRICKS = Reader(Family.TRICK, "tricks of a pile")
ROOM_IN_MOTION = Reader(Family.TRICK, "room in motion")
LAST_TRICK_KEY = Reader(Family.LAST_TRICK, "the key that shows the last trick")
LAST_TRICK_PILE = Reader(Family.LAST_TRICK, "the pile that holds the last trick")
COUNT_KEY = Reader(Family.SERIES, "the series' count, the key of the list")
BOCK_CHIP = Reader(Family.SERIES, "the Bock round's games to come")
GAME_LIST = Reader(Family.SERIES, "the list of the series' games")
LISTED_GAMES = Reader(Family.SERIES, "the keys of the listed games")
GAME_SHEET = Reader(Family.SERIES, "a game's sheet")
SKAT_PAIRS = Reader(Family.SERIES, "the skat lines of a game's sheet")
TAKER_DOTS = Reader(Family.SERIES, "the marks of who took the skat")
TRICK_COUNT = Reader(Family.SERIES, "a sheet trick's count")
SHEET_FAILURE = Reader(Family.SERIES, "the sentence of a sheet that could not be read")
AGENTS_PANEL = Reader(Family.AGENTS, "the panel of the agents the viewer may call or send away")
STANDING_ROWS = Reader(Family.SERIES_END, "the standings' rank rows")
STANDING_PLACE = Reader(Family.SERIES_END, "a rank's place")
STANDING_NAME = Reader(Family.SERIES_END, "a rank's name")
STANDING_NOTE = Reader(Family.SERIES_END, "a note under a rank's name")
STANDING_TOTAL = Reader(Family.SERIES_END, "a rank's total")
STANDING_AI_MARK = Reader(Family.SERIES_END, "a rank's mark that an agent held the seat")
SERIES_END_KEYS = Reader(Family.SERIES_END, "the keys that go on at the series' end")
NEXT_SERIES_LINE = Reader(Family.SERIES_END, "the line that tells what the next series begins with")
CLOSED_RANKS = Reader(Family.SERIES_END, "the ranks of an ended table")
CLOSED_GAMES = Reader(Family.SERIES_END, "the keys of an ended table's games")
NEWEST_CLOSED_GAME = Reader(Family.SERIES_END, "the key of an ended table's newest game")
LIST_FAILURE = Reader(Family.SERIES, "the sentence of a list of games that could not be read")
TILE_BOXES = Reader(Family.CALL, "the boxes of the occupied chairs' tiles, which the call is told")
WATCH_THE_HOLES = Reader(Family.CALL, "the watch on the chairs that stop being see-through")
HOLES_CLOSED = Reader(Family.CALL, "the seats of the chairs that stopped being see-through")


class RegionNotDrawnError(AssertionError):
    """A helper read a page whose look does not draw the helper's region yet."""


# The device switch of the look under construction, set before the page's own scripts run. A whole settings record a
# test stores keeps the switch on; a record that names the switch, as the page writes one after its person flipped it,
# stands as written.
NEW_LOOK_SWITCH_SCRIPT = Template("""(() => {
    const key = $key;
    const withSwitch = (text) => {
        let record = null;
        try {
            record = JSON.parse(text ?? "null");
        } catch {
            // A record the page cannot read either gives way to one with the switch alone.
        }
        return JSON.stringify({ [$field]: true, ...(typeof record === "object" ? record : null) });
    };
    try {
        const store = Storage.prototype.setItem;
        Storage.prototype.setItem = function (name, value) {
            store.call(this, name, name === key ? withSwitch(value) : value);
        };
        localStorage.setItem(key, localStorage.getItem(key));
    } catch {
        // A document without storage, like an empty tab, shows no table.
    }
})();""").substitute(key=json.dumps(SETTINGS_KEY), field=json.dumps(NEW_LOOK_SWITCH_FIELD))


_look_of_context: WeakKeyDictionary[BrowserContext, Look] = WeakKeyDictionary()


def record_look(context: BrowserContext, look: Look) -> None:
    """Every page of `context` shows the table on `look`, as its person switched it; no script is installed."""
    _look_of_context[context] = look


def show_on(context: BrowserContext, look: Look) -> None:
    """Every page of a fresh `context` shows the table on `look`, its device switch set before the page's scripts."""
    record_look(context, look)
    if look is not Look.TODAY:
        context.add_init_script(NEW_LOOK_SWITCH_SCRIPT)


def look_of(scope: Scope | Locator) -> Look:
    """The look `scope`'s page shows; a context nobody recorded runs no switch and shows today's surface."""
    if isinstance(scope, Page):
        page = scope
    elif isinstance(scope, Locator):
        page = scope.page
    else:
        page = scope.owner.page
    return _look_of_context.get(page.context, Look.TODAY)


def on_its_look[Side](scope: Scope | Locator, region: Family, readers: Mapping[Look, Side]) -> Side:
    """The reader of `scope`'s own look among `readers`, which read a part of `region`.

    A look without a reader there does not draw the region yet, and the read fails naming it.
    """
    look = look_of(scope)
    if look not in readers:
        message = f"the look {look} does not draw the region {region.value!r} yet"
        raise RegionNotDrawnError(message)
    return readers[look]


def cards_drawn(scope: Scope | Locator) -> list[tuple[str, str]]:
    """The suit and rank each face in `scope` shows, in the order the page draws them; both looks draw `CardFace`."""
    drawn = scope.locator(".card-face").evaluate_all(
        "(faces) => faces.map((face) => [face.dataset.suit, face.dataset.rank])"
    )
    return [(suit, rank) for suit, rank in drawn]


# Keeps on window.closedHoles the seat of each chair that stops being see-through, from now on; both looks mark such a
# chair with the attribute and carry its seat.
_WATCHING_THE_HOLES = """() => {
    window.closedHoles = [];
    new MutationObserver((records) => {
        for (const { target } of records) {
            if (!target.hasAttribute("data-see-through")) closedHoles.push(Number(target.dataset.seat));
        }
    }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ["data-see-through"] });
}"""


def watch_the_holes(scope: Scope) -> None:
    """From now on the page records on `window.closedHoles` each chair whose hole stops being see-through."""
    scope.locator("body").evaluate(_WATCHING_THE_HOLES)


_BOXES_OF_THE_OCCUPIED = """(chairs, [occupied, tile]) => chairs
    .filter((chair) => chair.querySelector(occupied))
    .sort((first, second) => first.dataset.seat - second.dataset.seat)
    .map((chair) => {
        const rect = chair.querySelector(tile).getBoundingClientRect();
        return { x: rect.x, y: rect.y, w: rect.width, h: rect.height };
    })"""


def occupied_boxes(chairs: Locator, *, occupied: str, tile: str) -> list[dict[str, float]]:
    """The box of the `tile` of each of `chairs` that has an `occupied` element, in seat order."""
    boxes: list[dict[str, float]] = chairs.evaluate_all(_BOXES_OF_THE_OCCUPIED, [occupied, tile])
    return boxes


def holes_closed(scope: Scope) -> list[int]:
    """The seats of the chairs that stopped being see-through since `watch_the_holes`."""
    seats: list[int] = scope.locator("body").evaluate("() => closedHoles")
    return seats


SERIES_LIST = text(SOURCE_LANGUAGE, "table.seriesList")
# Both looks draw the next series' sheet as one component under one class, so no reader tells them apart.
NEXT_SERIES_SHEET = ".sheet.next-series"


def game_list(scope: Scope) -> Locator:
    """The panel of the series' games, which both looks draw as a dialog under one name."""
    return scope.get_by_role("dialog", name=SERIES_LIST)


def game_sheet(scope: Scope, number: int) -> Locator:
    """The sheet of the game `number` inside the open list; both looks draw it as a group under one name."""
    return game_list(scope).get_by_role(
        "group", name=text(SOURCE_LANGUAGE, "table.sheetTitle", number=str(number)), exact=True
    )


def sheet_skat_pairs(sheet: Locator) -> Locator:
    """The skat lines of a game's sheet, each with who took it beside which card; both looks draw the same lines."""
    return sheet.locator(".skatline .pair")


def sheet_taker_dots(lines: Locator) -> Locator:
    """The marks that show who took the skat, inside the skat lines `lines`."""
    return lines.locator(".dot")


def sheet_trick_count(trick: Locator) -> Locator:
    """The count a trick of the sheet carries; its row's text cannot say it, as an index letter can be a digit."""
    return trick.locator(".pts")


def next_series_sheet(scope: Scope) -> Locator:
    """The sheet that changes the next series' length and rules, which both looks draw as one component."""
    return scope.locator(NEXT_SERIES_SHEET)
