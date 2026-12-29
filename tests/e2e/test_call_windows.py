"""In a call every chair of the new look is a window with nothing of Skat in it, which no turn moves."""

import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

import pytest
from agents.turn import StopOutcome
from playwright.sync_api import expect

from skat.engine.bidding import VALID_BIDS
from skat.engine.games import GameKind
from skat.table.asking import ASK_AGAIN_AFTER
from skat.table.auction import AuctionAction
from skat.web.auction import TABLE_AUCTION_BID_SUFFIX, TABLE_AUCTION_PASS_SUFFIX
from skat.web.declaring import TABLE_DECLARING_PUT_BACK_SUFFIX, TABLE_DECLARING_TAKE_SUFFIX
from skat.web.nudging import TABLE_NUDGE_SUFFIX
from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.bidding import BiddingTable, dealt_table, send, step
from tests.e2e.support.boxes import covered_by, lain_over
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.call_frame import (
    CALL_ORIGIN,
    FRAME,
    HOPIN_FRAME_SIZES,
    THREE_CHAIRS,
    TWO_FRAMES,
    in_the_greeting_call,
    place_all,
    serve_on_the_frame_site,
    table_url,
    wait_for_seats,
)
from tests.e2e.support.declaring import (
    LAMPE_PLAY_HAND,
    OUVERT_RUNG,
    DeclaringTable,
    bid_value,
    bids,
    chooses,
    discards,
    passes,
)
from tests.e2e.support.hands import PlayingTable, deal_playing_table
from tests.e2e.support.kontra import (
    FIRST_CARD_OPTIONS,
    ContestedTable,
    FirstCardTable,
    LeadingTable,
    say_kontra_as_an_opponent,
    say_re_as_the_declarer,
)
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.people import DESKTOP, FORM_FACTORS, PHONE
from tests.e2e.support.ramsch_stage import RamschStageTable
from tests.e2e.support.table_menu import open_table_menu
from tests.e2e.support.tables import (
    call_through_the_api,
    chairs_of,
    open_new_table,
    sit_through_the_api,
    table_id_of,
    watch,
)
from tests.e2e.support.waited_clock import WaitedClock
from tests.support.played_game import CARDS_IN_A_GAME
from tests.support.sign_in_settings import A_CALLERS_GROUP

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator, Mapping, Sequence

    from agents.member import Standing
    from playwright.sync_api import FloatRect, Frame, Locator, Page

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.declaring import AuctionCall
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e


def screen_of(form_factor: dict[str, Any]) -> tuple[int, int]:
    return form_factor["viewport"]["width"], form_factor["viewport"]["height"]


# The call app's frames on a phone and a desktop, and a phone's and a desktop's screen, filled.
SIZES = [*HOPIN_FRAME_SIZES.values(), screen_of(PHONE), screen_of(DESKTOP)]
# An upright frame a little taller than the smallest phone's, which is still too short for the bid panel.
SHORT_UPRIGHT_FRAME = (390, 760)
# Names longer than any box of the surface, for the opener and the two who join.
OVERLONG_NAMES = (
    "maximiliane-charlotte-mustermann-hohenfels-a1b2c",
    "christiane-elisabeth-brandenburg-hohenstein-d3e4f",
    "friederike-wilhelmine-wackernagel-ost-g5h6i",
)
INVITATION_WITHIN_SECONDS = 20
# The seat a watcher sees at the near side.
NEAR_SEAT = 3
CARDS_LAID = 2
WINDOWS = ".chair > .portrait"
FAR_CHAIRS = ".chair:is([data-place='left'], [data-place='right'])"
# Everything of Skat that stands on the table; a thrown emote, the result card and a panel the viewer opened apart.
MARKS = (
    ".chair .card",
    ".chair .tag",
    ".chair .bubble",
    ".chair .grumble",
    ".chair .seat-stamp",
    ".chair .rung",
    ".chair .tap",
    ".chair .backs i:not(.leaving)",
    ".chair .pile i",
    ".chair .open-hand li",
    ".chair .free-act",
    ".trick .laid",
    ".holding .held",
    ".skat-card",
    ".deck",
    ".plaque-row > *",
    ".badge",
    ".top .eyes .mark",
    ".top button",
    ".top a",
    ".play-row button",
    ".bid button",
    ".declare button",
    ".last-key",
    ".tray-key",
)
# What may not cover an agent's name and AI mark.
OVER_A_PLATE = (
    ".bid",
    ".declare",
    ".chair .bubble",
    ".chair .seat-stamp",
    ".chair .rung",
    ".chair .grumble",
    ".holding .held",
    ".laid",
)
# The call's three switches at the top left of an agent's window.
SWITCHES_WIDTH = 86
SWITCHES_HEIGHT = 32
# A cowbell jolts a window by a share of its height, which stays under the 30 px at which the call app drops presses.
TALLEST_WINDOW = 330
LARGE_SCREENS = ((2544, 1300), (2560, 1440))
# An upright frame so low that the open menu reaches down beside the own chair of a long name.
LOW_FRAME = (360, 380)
RING = "rgb(1, 2, 3)"
TURN_RING = "rgb(4, 5, 6)"
MARK_THE_RINGS = f"""table => {{
    table.style.setProperty("--window-ring", "0 0 0 3px {RING}");
    table.style.setProperty("--window-turn", "0 0 0 3px {TURN_RING}");
}}"""
# What the header's badge says, read word by word: a name in it stands on one line and may be cut at its end, where an
# ellipsis says so, and every other word, number and the points' bar stands whole in the badge and in each box that
# clips it. A word parted from a name keeps a visible gap to it.
BADGE_FAULTS = """(badge, names) => {
    const holds = (box, inner) => inner.left >= box.left - 1 && inner.right <= box.right + 1
        && (inner.top + inner.bottom) / 2 >= box.top && (inner.top + inner.bottom) / 2 <= box.bottom
    const clipping = element => {
        const found = []
        for (let at = element; at !== badge; at = at.parentElement) {
            if (getComputedStyle(at).overflow !== 'visible') found.push(at)
        }
        return [...found, badge]
    }
    const boxes = element => clipping(element).map(at => at.getBoundingClientRect())
    const faults = []
    const texts = document.createTreeWalker(badge, NodeFilter.SHOW_TEXT)
    for (let text = texts.nextNode(); text; text = texts.nextNode()) {
        const said = text.textContent
        const rectsOf = (from, to) => {
            const range = document.createRange()
            range.setStart(text, from)
            range.setEnd(text, to)
            return [...range.getClientRects()].filter(rect => rect.width > 0)
        }
        const named = names.filter(name => said.includes(name)).map(name => [said.indexOf(name), name.length])
        for (const [at, length] of named) {
            const rects = rectsOf(at, at + length)
            if (new Set(rects.map(rect => Math.round(rect.top))).size > 1) {
                faults.push(`${said.slice(at, at + length)} wraps`)
            }
            const cutBy = clipping(text.parentElement)
                .find(box => !rects.every(rect => holds(box.getBoundingClientRect(), rect)))
            if (cutBy && getComputedStyle(cutBy).textOverflow !== 'ellipsis') {
                faults.push(`${said.slice(at, at + length)} is cut with no ellipsis`)
            }
        }
        for (const word of said.matchAll(/\\S+/g)) {
            const inName = named.some(([at, length]) => word.index < at + length && word.index + word[0].length > at)
            if (inName) continue
            const around = boxes(text.parentElement)
            const rects = rectsOf(word.index, word.index + word[0].length)
            if (rects.length === 0 || !rects.every(rect => around.every(box => holds(box, rect)))) {
                faults.push(`${word[0]} is cut`)
            }
        }
    }
    for (const bar of badge.querySelectorAll('.track')) {
        if (!boxes(bar).every(box => holds(box, bar.getBoundingClientRect()))) faults.push('the points bar is cut')
    }
    for (const name of badge.querySelectorAll('.named > span')) {
        const after = name.nextSibling
        const at = after?.textContent.search(/\\S/)
        if (!(at > 0)) continue
        const range = document.createRange()
        range.setStart(after, at)
        range.setEnd(after, at + 1)
        if (range.getBoundingClientRect().left - name.getBoundingClientRect().right < 1) {
            faults.push(`${name.textContent} runs into the word after it`)
        }
    }
    return faults
}"""


@pytest.fixture(scope="module")
def server_clock() -> WaitedClock:
    return WaitedClock()


@pytest.fixture(scope="module")
def framing_server(
    e2e_server: RunningServer, tmp_path_factory: pytest.TempPathFactory, server_clock: WaitedClock
) -> Iterator[RunningServer]:
    yield from serve_on_the_frame_site(
        e2e_server, tmp_path_factory.mktemp("call-windows"), clock=server_clock, call_origin=CALL_ORIGIN
    )


@contextmanager
def in_a_call(
    person: Page, coverage: BrowserCoverage, server: RunningServer, table_id: str, page_errors: list[str]
) -> Generator[tuple[Page, Frame]]:
    """`person`'s table in the call's frame, in a tab of its own, with the call's page around it and the frame."""
    page = record_page_errors(person.context.new_page(), page_errors)
    page.clock.install()
    address = table_url(server, f"{TABLE_PAGE_PREFIX}{table_id}")
    with in_the_greeting_call(page, coverage, server, address, greets=True, filling_the_screen=True) as frame:
        expect(chairs_of(page.frame_locator(FRAME))).to_have_count(THREE_CHAIRS)
        yield page, frame
    page.close()


def place_every_seat(page: Page) -> None:
    """The call places every key of the seats it is told, so each of those chairs is see-through."""
    wait_for_seats(page)
    page.evaluate("placeEverySeats = true")
    place_all(page)


def at_every_size(
    page: Page, frame: Frame, *, held: bool = False, sizes: Sequence[tuple[int, int]] = SIZES
) -> Iterator[tuple[int, int]]:
    """Each size in turn. A page whose clock is `held` draws its next frames only as the test lets time run."""
    for width, height in sizes:
        page.set_viewport_size({"width": width, "height": height})
        if held:
            page.clock.run_for(100)
        else:
            frame.evaluate(TWO_FRAMES)
        yield width, height


def shots_in(output_path: str) -> Path:
    directory = Path(output_path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def expect_nothing_of_skat_in_a_window(
    page: Page, frame: Frame, shots: Path, state: str, *, held: bool = False
) -> None:
    for width, height in at_every_size(page, frame, held=held):
        page.screenshot(path=shots / f"{state}-{width}x{height}.png")
        assert covered_by(frame, WINDOWS, MARKS) == [], f"{state} at {width}x{height}"


def expect_the_badge_to_cut_nothing_but_names(page: Page, frame: Frame, *, held: bool = False) -> None:
    names = frame.locator(".chair .name").all_text_contents()
    faults = {}
    for width, height in at_every_size(page, frame, held=held):
        if found := frame.locator(".badge").evaluate(BADGE_FAULTS, names):
            faults[f"{width}x{height}"] = found
    assert faults == {}


def expect_the_skat_off_every_waited_key(
    page: Page, frame: Frame, shots: Path, state: str, *, seen_above_the_panel: bool = False
) -> None:
    """The face-down skat is painted over no key of the panel which the table waits for. Where the panel leaves a part
    of the skat free, `seen_above_the_panel`, nothing is painted over the top of its cards."""
    place_every_seat(page)
    expect(frame.locator(".skat-card")).to_have_count(2)
    # Taps pass through the skat, so only for this reading does a hit test see where its cards are painted.
    frame.locator(".skat").evaluate("skat => skat.style.pointerEvents = 'auto'")
    for width, height in at_every_size(page, frame):
        page.screenshot(path=shots / f"{state}-{width}x{height}.png")
        for down in (0.1, 0.5, 0.9):
            under = lain_over(frame, ".declare button", across=(0.1, 0.25, 0.5, 0.75, 0.9), down=down)
            assert under == [], f"{state} at {width}x{height}, {down} down"
        if seen_above_the_panel:
            assert lain_over(frame, ".skat-card", across=(0.5,), down=0.1) == [], f"{state} at {width}x{height}"


def rings_of(frame: Frame) -> list[dict[str, Any]]:
    """For each chair, whether it is on turn and see-through, and how its window is drawn."""
    return frame.locator(".chair").evaluate_all(
        """chairs => chairs.map((chair) => {
            const style = getComputedStyle(chair.querySelector(":scope > .portrait"));
            return {
                onTurn: chair.dataset.turn === "true",
                seeThrough: "seeThrough" in chair.dataset,
                shadow: style.boxShadow,
                opacity: style.opacity,
                filter: style.filter,
            };
        })"""
    )


def expect_the_bid_panel_under_the_far_chairs(page: Page, frame: Frame) -> None:
    """At every size the bid panel leaves each far plate and its backs free, and no far coaster lies under a word."""
    plates_and_backs = (f"{FAR_CHAIRS} .card", f"{FAR_CHAIRS} .backs i:not(.leaving)")
    for width, height in at_every_size(page, frame, sizes=(*SIZES, SHORT_UPRIGHT_FRAME)):
        assert covered_by(frame, ".bid", plates_and_backs) == [], f"{width}x{height}"
        assert covered_by(frame, f"{FAR_CHAIRS} .bubble", (f"{FAR_CHAIRS} .tap",)) == [], f"{width}x{height}"


def expect_the_look_s_rings(frame: Frame) -> None:
    """Each window wears its ring, and the ring of a see-through one is neither dimmed nor greyed."""
    for chair in rings_of(frame):
        assert (TURN_RING if chair["onTurn"] else RING) in chair["shadow"]
        assert (RING if chair["onTurn"] else TURN_RING) not in chair["shadow"]
        if chair["seeThrough"]:
            assert (chair["opacity"], chair["filter"]) == ("1", "none")


def off_centre(sheet: Locator) -> list[str]:
    """The parts of `sheet` that do not stand in its middle; the eyes' bar, which keeps its own width, apart."""
    return sheet.evaluate(
        """sheet => {
            const middle = (box) => box.left + box.width / 2;
            const box = sheet.getBoundingClientRect();
            const { paddingLeft, paddingRight } = getComputedStyle(sheet);
            const own = middle(box) + (parseFloat(paddingLeft) - parseFloat(paddingRight)) / 2;
            return [...sheet.querySelectorAll(":scope > :not(.eyes)")]
                .filter((part) => Math.abs(middle(part.getBoundingClientRect()) - own) > 1)
                .map((part) => part.className);
        }"""
    )


def window_boxes(frame: Frame) -> list[FloatRect | None]:
    return [window.bounding_box() for window in frame.locator(WINDOWS).all()]


def nudge_the_agent_the_auction_waits_for(
    table: BiddingTable, seated: dict[int, Page], name: str, server_clock: WaitedClock
) -> None:
    """The seated people pass until the auction waits for the agent `name`, then one of them nudges it behind the
    page a minute later.
    """
    nudger = next(iter(seated.values()))
    agent_seat = next(chair["seat"] for chair in table.answer_to(nudger)["chairs"] if chair["occupant_name"] == name)
    while (turn := table.answer_to(nudger)["hand"]["auction"]["turn_seat"]) != agent_seat:
        step(seated[turn], table, AuctionAction.PASS)
    server_clock.pass_seconds(ASK_AGAIN_AFTER)
    nudge = {"version": table.answer_to(nudger)["version"], "seat": agent_seat, "nudges": 0}
    send(nudger, table, TABLE_NUDGE_SUFFIX, nudge, keyed=False)


def the_turn_seat(table: PlayingTable) -> int:
    return table.declaring.view(table.declaring.declarer_seat)["hand"]["auction"]["turn_seat"]


def deal_long_named_table(
    open_person: Callable[..., Page],
    server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    declaring: type[DeclaringTable],
    names: tuple[str, str, str] = ("maximiliane-mustermann", "leonardo-da-vinci", "theodora-hohenstein"),
) -> PlayingTable:
    """A dealt table on a phone whose names fill a plate: a short one leaves room for whatever hangs on it."""
    return deal_playing_table(
        open_person,
        server,
        member_of,
        page_errors,
        {**PHONE, "server": server},
        console=False,
        declaring=declaring,
        opener_name=names[0],
        joiners=names[1:],
    )


def expect_the_rings_once_placed(page: Page, frame: Frame) -> None:
    """Once the call places every seat, each window wears the look's own rings, marked here to tell them apart."""
    place_every_seat(page)
    frame.locator("main[data-look='lampe']").evaluate(MARK_THE_RINGS)
    expect_the_look_s_rings(frame)


def expect_the_result_centred_once_no_chair_is_on_turn(page: Page, frame: Frame) -> None:
    """A finished hand leaves every ring at rest, and the framed result card's parts stand in its middle."""
    expect(frame.locator(".chair[data-turn='true']")).to_have_count(0)
    expect(frame.locator(".result .summary")).to_be_visible()
    expect_the_rings_once_placed(page, frame)
    for width, height in at_every_size(page, frame):
        if height > width:
            assert off_centre(frame.locator(".result .summary")) == [], f"result at {width}x{height}"


def expect_the_windows_clear_through_a_nudge(
    page: Page, frame: Frame, watching_page: Page, watching: Frame, shots: Path, server_clock: WaitedClock
) -> None:
    """The nudger and a watcher see the rung bell and the grumble, which cover no window, name or AI mark."""
    place_every_seat(page)
    place_every_seat(watching_page)
    page.clock.fast_forward(int(ASK_AGAIN_AFTER * 500))
    server_clock.pass_seconds(ASK_AGAIN_AFTER)
    page.clock.fast_forward(int(ASK_AGAIN_AFTER * 500))
    bell = frame.locator(".tap.bell")
    expect(bell).to_have_count(1)
    for held in (page, watching_page):
        held.clock.pause_at(held.evaluate("Date.now()") + 1000)
    bell.click()
    for shown, table_frame, state in ((page, frame, "nudge"), (watching_page, watching, "watching-nudge")):
        expect(table_frame.locator(".rung")).to_have_count(1)
        expect(table_frame.locator(".grumble")).to_have_count(1)
        expect_nothing_of_skat_in_a_window(shown, table_frame, shots, state, held=True)
        for width, height in at_every_size(shown, table_frame, held=True):
            over_a_name = (".chair .rung", ".chair .grumble", ".chair .bubble")
            hidden = covered_by(table_frame, ".chair :is(.name, .ki)", over_a_name)
            assert hidden == [], f"{state} at {width}x{height}"
    near = watching.locator(".chair[data-place='near']")
    for width, height in at_every_size(watching_page, watching, held=True):
        if height > width:
            name_box = near.locator(".name").bounding_box()
            coaster = near.locator(".tap.coaster").bounding_box()
            assert name_box is not None
            assert coaster is not None
            assert coaster["y"] >= name_box["y"] + name_box["height"], f"{width}x{height}"


def expect_the_own_words_over_the_bid_panel(page: Page, frame: Frame) -> None:
    """What the viewer said reaches into the bid panel's lower edge of a phone's frame and is read there."""
    width, height = HOPIN_FRAME_SIZES["374x564"]
    page.set_viewport_size({"width": width, "height": height})
    expect(frame.locator(".chair[data-mine='true'] .bubble")).to_be_visible()
    frame.evaluate(TWO_FRAMES)
    assert lain_over(frame, ".chair[data-mine='true'] .bubble", across=(0.5,), down=0.1) == []


def expect_the_open_menu_over_the_own_chair(page: Page, frame: Frame) -> None:
    width, height = LOW_FRAME
    page.set_viewport_size({"width": width, "height": height})
    frame.evaluate(TWO_FRAMES)
    open_table_menu(page.frame_locator(FRAME))
    assert lain_over(frame, ".menu-panel .row", across=(0.03, 0.5), down=0.5) == []


def test_nothing_of_skat_lies_in_a_window_through_play_bidding_a_coaster_and_a_nudge(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    server_clock: WaitedClock,
    page_errors: list[str],
    output_path: str,
) -> None:
    shots = shots_in(output_path)
    table = deal_long_named_table(open_person, framing_server, member_of, page_errors, ContestedTable)
    say_kontra_as_an_opponent(table)
    for _ in range(CARDS_LAID):
        table.play_through_the_api(sorted(table.legal_cards(table.turn_seat()))[0])
    table_id = table.declaring.table_id
    seated = table.pages[table.seat_at["forehand"]]

    for person, state in ((seated, "play"), (table.watcher, "watching-play")):
        with in_a_call(person, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
            expect(frame.locator(".laid")).to_have_count(CARDS_LAID)
            expect(frame.locator(".seat-stamp")).to_have_count(1)
            expect_the_rings_once_placed(page, frame)
            expect_nothing_of_skat_in_a_window(page, frame, shots, state)

    table.play_out(CARDS_IN_A_GAME - CARDS_LAID)
    with in_a_call(seated, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
        expect_the_result_centred_once_no_chair_is_on_turn(page, frame)

    table.start_the_next_hand()
    declaring = table.declaring
    seat_at = {chair["hand"]["position"]: chair["seat"] for chair in declaring.chairs()}
    declaring.step(seat_at["middlehand"], TABLE_AUCTION_BID_SUFFIX, value=VALID_BIDS[0])
    declaring.step(seat_at["forehand"], TABLE_AUCTION_PASS_SUFFIX)
    awaited = seat_at["rearhand"]
    nudger = declaring.people[seat_at["middlehand"]]

    with in_a_call(declaring.people[awaited], browser_coverage, framing_server, table_id, page_errors) as (page, frame):
        expect(frame.locator(".bid")).to_be_visible()
        expect(frame.locator(".tap.coaster")).to_have_count(THREE_CHAIRS)
        expect(frame.locator(".chair[data-out='true']")).to_have_count(1)
        expect_the_rings_once_placed(page, frame)
        expect_nothing_of_skat_in_a_window(page, frame, shots, "bidding")
        expect_the_bid_panel_under_the_far_chairs(page, frame)

    with in_a_call(nudger, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
        expect(frame.locator(".bid")).to_be_visible()
        expect_the_own_words_over_the_bid_panel(page, frame)
        expect_the_open_menu_over_the_own_chair(page, frame)

    with (
        in_a_call(nudger, browser_coverage, framing_server, table_id, page_errors) as (page, frame),
        in_a_call(table.watcher, browser_coverage, framing_server, table_id, page_errors) as (watching_page, watching),
    ):
        expect_the_windows_clear_through_a_nudge(page, frame, watching_page, watching, shots, server_clock)
    assert page_errors == []


class FullBadgeTable(FirstCardTable):
    """A table whose header says all it can while the first card waits: running points, a Bock round, which the game
    before started with its Re, and a Kontra.
    """

    options: ClassVar[Mapping[str, object]] = {
        "kontra": FIRST_CARD_OPTIONS,
        "bock": {"triggers": ["re"], "overlap": "append"},
        "show_running_points": True,
    }


def test_the_badge_lies_in_no_window_and_cuts_nothing_but_names_however_much_it_says(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
) -> None:
    table = deal_long_named_table(
        open_person, framing_server, member_of, page_errors, FullBadgeTable, names=OVERLONG_NAMES
    )
    say_kontra_as_an_opponent(table)
    say_re_as_the_declarer(table)
    table.play_out(CARDS_IN_A_GAME)
    table.start_the_next_hand()
    table.declaring.bid_the_next_hand()
    table = table.declare_the_next_game()
    say_kontra_as_an_opponent(table)
    seated = table.pages[table.seat_at["forehand"]]

    for person, state in ((seated, "first-card-waits"), (table.watcher, "watching-first-card-waits")):
        table_id = table.declaring.table_id
        with in_a_call(person, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
            expect(frame.locator(".summary .said")).to_have_count(2)
            expect(frame.locator(".summary .eyes")).to_have_count(1)
            expect(frame.locator(".summary .wait")).to_be_visible()
            place_every_seat(page)
            expect_the_badge_to_cut_nothing_but_names(page, frame)
            expect_nothing_of_skat_in_a_window(page, frame, shots_in(output_path), state)
            for width, height in at_every_size(page, frame):
                if width > height:
                    assert covered_by(frame, ".lamp", (".badge",)) == [], f"badge over the lamp at {width}x{height}"
    assert page_errors == []


def test_the_badge_lies_in_no_window_and_cuts_nothing_but_long_names_in_the_auction_and_over_the_skat(
    open_person: Callable[..., Page],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
) -> None:
    table = dealt_table(
        open_person,
        framing_server,
        page_errors,
        {**PHONE, "server": framing_server},
        opener_name=OVERLONG_NAMES[0],
        joiners=OVERLONG_NAMES[1:],
    )
    step(table.middlehand, table, AuctionAction.BID, VALID_BIDS[0])
    chairs = table.answer_to(table.middlehand)["chairs"]
    bidder = next(chair["occupant_name"] for chair in chairs if chair["is_mine"])
    with in_a_call(table.watcher, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
        expect(frame.locator(".badge .by")).to_contain_text(bidder)
        expect_the_badge_to_cut_nothing_but_names(page, frame)
        # The page's clock is held, so the moment the auction is won stands while every size is read.
        page.clock.pause_at(page.evaluate("Date.now()") + 1000)
        step(table.forehand, table, AuctionAction.PASS)
        step(table.rearhand, table, AuctionAction.PASS)
        expect(frame.locator(".badge .says")).to_contain_text(str(VALID_BIDS[0]))
        expect(frame.locator(".badge .says")).to_contain_text(bidder)
        expect_the_badge_to_cut_nothing_but_names(page, frame, held=True)
        page.clock.resume()  # The clock is the watcher's whole context's, which the next tab keeps.
    with in_a_call(table.watcher, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
        expect(frame.locator(".badge .says")).to_contain_text(chooses(bidder))
        expect_the_badge_to_cut_nothing_but_names(page, frame)
    version = table.answer_to(table.middlehand)["version"]
    send(table.middlehand, table, TABLE_DECLARING_TAKE_SUFFIX, {"version": version})

    for person, state in ((table.forehand, "skat-taken"), (table.watcher, "watching-skat-taken")):
        with in_a_call(person, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
            says = frame.locator(".badge .says")
            expect(says).to_contain_text(bid_value(VALID_BIDS[0]))
            place_every_seat(page)
            expect_nothing_of_skat_in_a_window(page, frame, shots_in(output_path), state)
            expect_the_badge_to_cut_nothing_but_names(page, frame)
    assert page_errors == []


def test_the_badge_of_a_ramsch_cuts_nothing_but_the_long_name_of_who_chooses_or_discards(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
) -> None:
    table = RamschStageTable(
        open_person,
        framing_server,
        member_of,
        page_errors,
        {**PHONE, "server": framing_server},
        rule="jacks-stay",
        console=False,
        names=OVERLONG_NAMES,
    )
    table_id = table.api_path.rsplit("/", 1)[1]
    forehand = table.name_of("forehand")
    for sentence in (chooses, discards):
        if sentence is discards:
            table.take("forehand")
        with in_a_call(table.watcher, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
            expect(frame.locator(".summary .acting")).to_contain_text(sentence(forehand))
            expect_the_badge_to_cut_nothing_but_names(page, frame)
    assert page_errors == []


class ThirdSeatDeclaresTable(DeclaringTable):
    """The third seat, which a watcher sees at the near side, wins the auction, whatever position it was dealt."""

    winning: ClassVar[dict[str, tuple[AuctionCall, ...]]] = {
        "forehand": LeadingTable.auction,
        "middlehand": DeclaringTable.auction,
        "rearhand": (passes("middlehand"), bids("rearhand", VALID_BIDS[0]), passes("forehand")),
    }

    def _name_the_declarer(self, seat_at: dict[str, int]) -> None:
        self.declarer_position = next(position for position, seat in seat_at.items() if seat == NEAR_SEAT)
        self.auction = self.winning[self.declarer_position]
        super()._name_the_declarer(seat_at)


@pytest.mark.parametrize(("open_game", "played"), [(True, 0), (False, 18)], ids=["open-hand", "taken-tricks"])
def test_a_watchers_near_chair_keeps_its_cards_and_tricks_clear_of_the_keys(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
    open_game: bool,
    played: int,
) -> None:
    declaring = ThirdSeatDeclaresTable(
        open_person,
        framing_server,
        member_of,
        page_errors,
        {**PHONE, "server": framing_server},
        console=False,
    )
    declaring.declare_through_the_api(
        action="declare",
        game="grand",
        hand=True,
        ouvert=open_game,
        announcement="schwarz" if open_game else "none",
    )
    table = PlayingTable(declaring, None)
    table.game = GameKind.GRAND
    table.play_until_the_declarer_takes_a_trick(at_most=played)
    held = ".open-hand li" if open_game else ".pile i"

    table_id = declaring.table_id
    with in_a_call(table.watcher, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
        expect(frame.locator(f".chair[data-place='near'] {held}").first).to_be_visible()
        place_every_seat(page)
        cards = (".chair .open-hand li", ".chair .pile i", ".chair .pile b", ".chair .backs i:not(.leaving)")
        for width, height in at_every_size(page, frame):
            page.screenshot(path=shots_in(output_path) / f"near-{width}x{height}.png")
            assert covered_by(frame, ".tray-key, .last-key", cards) == [], f"at {width}x{height}"
            assert covered_by(frame, WINDOWS, MARKS) == [], f"at {width}x{height}"
    assert page_errors == []


def expect_the_agents_window_to_keep_its_place(page: Page, frame: Frame, name: str) -> None:
    """Placing the seats hides the agent's figure, moves no window and posts each one as a rect with round corners."""
    figure = frame.locator(f".chair:has(.name:text-is('{name}')) > .portrait svg.agent")
    expect(figure).to_be_visible()
    wait_for_seats(page)
    unplaced = window_boxes(frame)
    place_every_seat(page)
    expect(figure).to_be_hidden()
    assert window_boxes(frame) == unplaced
    seats = page.evaluate("lastSeats()")["seats"]
    assert {seat["shape"] for seat in seats} == {"rect"}
    assert all(corner > 0 for seat in seats for corner in seat["radius"].values())
    frame.locator("main[data-look='lampe']").evaluate(MARK_THE_RINGS)
    expect_the_look_s_rings(frame)


def expect_the_agents_name_whole(frame: Frame, size: str) -> None:
    whole = frame.locator(".chair:has(.ki) .name").evaluate("name => name.scrollWidth <= name.clientWidth")
    assert whole, f"the agent's name is cut off at {size}"


def expect_the_agents_switches_beside_its_plate(page: Page, frame: Frame, shots: Path, *, name_fits: bool) -> None:
    """At every size the agent's window holds the call's switches and its plate keeps the name and the AI mark."""
    for width, height in at_every_size(page, frame):
        box = frame.locator(".chair:has(.ki) > .portrait").bounding_box()
        assert box is not None
        shown_width = min(box["x"] + box["width"], width) - max(box["x"], 0)
        shown_height = min(box["y"] + box["height"], height) - max(box["y"], 0)
        assert shown_width >= SWITCHES_WIDTH, f"{width}x{height}"
        assert shown_height > SWITCHES_HEIGHT, f"{width}x{height}"
        assert covered_by(frame, ".chair:has(.ki) :is(.name, .ki)", OVER_A_PLATE) == []
        if name_fits:
            expect_the_agents_name_whole(frame, f"{width}x{height}")
        assert covered_by(frame, WINDOWS, MARKS) == [], f"agent at {width}x{height}"
        page.screenshot(path=shots / f"agent-{width}x{height}.png")


def expect_a_stopped_agents_plate_over_the_bid_panel(
    page: Page,
    frame: Frame,
    table: BiddingTable,
    seated: dict[int, Page],
    agent: ListeningAgent,
    standing: Standing,
    name: str,
) -> None:
    """The agent on turn that states why it stopped has the fullest plate, which the owner's bid panel leaves free.
    The owner bids and the other person passes until the auction waits for the agent, so the owner keeps the panel.
    """
    owner = seated[1]
    chairs = table.answer_to(owner)["chairs"]
    agent_seat = next(chair["seat"] for chair in chairs if chair["occupant_name"] == name)
    while (turn := table.answer_to(owner)["hand"]["auction"]["turn_seat"]) != agent_seat:
        if turn == 1:
            step(owner, table, AuctionAction.BID, VALID_BIDS[0])
        else:
            step(seated[turn], table, AuctionAction.PASS)
    agent.state_turn(standing, stopped=StopOutcome.BUDGET_SPENT)
    expect(frame.locator(".chair:has(.ki) .stopped")).to_have_count(1)
    expect(frame.locator(".chair:has(.ki) .tag.turn")).to_have_count(1)
    for width, height in at_every_size(page, frame):
        assert covered_by(frame, ".bid", (".chair:has(.ki) .card",)) == [], f"stopped at {width}x{height}"
    agent.state_turn(standing)
    expect(frame.locator(".chair .stopped")).to_have_count(0)


@pytest.mark.parametrize(
    ("watching", "name"),
    [(False, "Leonardo"), (True, "Leonardo"), (False, "Wolfgang-Amadeus")],
    ids=["seated", "watching", "seated-long-name"],
)
@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_an_agents_window_holds_its_switches_beside_a_plate_that_keeps_its_name_and_ai_mark(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
    server_clock: WaitedClock,
    watching: bool,
    name: str,
) -> None:
    # A longer name than a plate holds ends in an ellipsis; its AI mark stays uncovered like any other.
    name_fits = name == "Leonardo"
    owner = open_person(server=framing_server, username=f"felix-{uuid.uuid4().hex[:8]}", groups=(A_CALLERS_GROUP,))
    path = open_new_table(owner, framing_server)
    other = open_person(server=framing_server, username=f"ben-{uuid.uuid4().hex[:8]}")
    watch(other, framing_server, path)
    agent = ListeningAgent(framing_server, member_of(owner).account.id, name, f"agent-{uuid.uuid4().hex[:8]}")
    viewer = owner
    try:
        if watching:
            # A watcher's near chair is the third, so the agent takes it once the second is taken.
            sit_through_the_api(other, framing_server, path, 2)
            viewer = open_person(server=framing_server, username=f"dora-{uuid.uuid4().hex[:8]}")
            watch(viewer, framing_server, path)
        call_through_the_api(owner, framing_server, path, name, INVITATION_WITHIN_SECONDS)
        standing = agent.invitation_within(owner, INVITATION_WITHIN_SECONDS)
        agent.accept(standing)
        if not watching:
            sit_through_the_api(other, framing_server, path, 3)
        with in_a_call(viewer, browser_coverage, framing_server, table_id_of(path), page_errors) as (page, frame):
            expect(frame.locator(".chair .ki")).to_have_count(1)
            expect(frame.locator(".chair[data-place='near'] .ki")).to_have_count(int(watching))
            expect_the_agents_window_to_keep_its_place(page, frame, name)
            expect_the_agents_switches_beside_its_plate(page, frame, shots_in(output_path), name_fits=name_fits)

            table = BiddingTable(framing_server, table_id_of(path), owner, owner, owner, owner)
            seated = {1: owner, 2 if watching else 3: other}
            if not watching:
                expect_a_stopped_agents_plate_over_the_bid_panel(page, frame, table, seated, agent, standing, name)
            page.clock.pause_at(page.evaluate("Date.now()") + 1000)
            nudge_the_agent_the_auction_waits_for(table, seated, name, server_clock)
            expect(frame.locator(".grumble")).to_have_count(1)
            expect(frame.locator(".rung")).to_have_count(1)
            for width, height in at_every_size(page, frame, held=True):
                page.screenshot(path=shots_in(output_path) / f"agent-nudged-{width}x{height}.png")
                assert covered_by(frame, ".chair:has(.ki) :is(.name, .ki)", OVER_A_PLATE) == [], f"{width}x{height}"
                assert covered_by(frame, WINDOWS, MARKS) == [], f"agent nudged at {width}x{height}"
                if name_fits:
                    expect_the_agents_name_whole(frame, f"{width}x{height} once nudged")
    finally:
        agent.close()
    assert page_errors == []


def test_the_viewers_own_laid_card_stays_off_their_own_plate(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
) -> None:
    shots = shots_in(output_path)
    # The declarer leads, so their own card lies on the felt and their plate says that they declare.
    table = deal_long_named_table(open_person, framing_server, member_of, page_errors, LeadingTable)
    table.play_through_the_api(sorted(table.legal_cards(table.turn_seat()))[0])
    declarer = table.pages[table.declarer_seat]
    with in_a_call(declarer, browser_coverage, framing_server, table.declaring.table_id, page_errors) as (page, frame):
        expect(frame.locator(".trick .laid[data-slot='near']")).to_have_count(1)
        place_every_seat(page)
        for width, height in at_every_size(page, frame):
            page.screenshot(path=shots / f"own-card-{width}x{height}.png")
            over_the_plate = covered_by(frame, ".chair[data-mine='true'] .card", (".trick .laid",))
            assert over_the_plate == [], f"{width}x{height}"
    assert page_errors == []


def test_the_skat_lies_on_no_key_the_declarer_is_waited_for(
    open_person: Callable[..., Page],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
) -> None:
    shots = shots_in(output_path)
    table = dealt_table(open_person, framing_server, page_errors, {**PHONE, "server": framing_server})
    declarer = table.middlehand
    step(declarer, table, AuctionAction.BID, VALID_BIDS[0])
    step(table.forehand, table, AuctionAction.PASS)
    step(table.rearhand, table, AuctionAction.PASS)
    with in_a_call(declarer, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
        expect_the_skat_off_every_waited_key(page, frame, shots, "choosing", seen_above_the_panel=True)
        # Every announcement of a hand game gives the panel its most rows.
        for name in (LAMPE_PLAY_HAND, text(SOURCE_LANGUAGE, "game.grand"), OUVERT_RUNG):
            frame.locator(".declare button", has_text=name).click()
        expect(frame.locator(".declare .level", has_text=OUVERT_RUNG)).to_have_attribute("aria-pressed", "true")
        expect_the_skat_off_every_waited_key(page, frame, shots, "hand-ouvert")

    send(declarer, table, TABLE_DECLARING_TAKE_SUFFIX, {"version": table.answer_to(declarer)["version"]})
    answer = table.answer_to(declarer)
    put_back = {"version": answer["version"], "cards": answer["hand"]["own_cards"][:2]}
    send(declarer, table, TABLE_DECLARING_PUT_BACK_SUFFIX, put_back)
    with in_a_call(declarer, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
        expect_the_skat_off_every_waited_key(page, frame, shots, "declaring")
    assert page_errors == []


def test_the_skat_lies_on_no_key_of_the_ramsch_s_pushing(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
) -> None:
    table = RamschStageTable(
        open_person,
        framing_server,
        member_of,
        page_errors,
        {**PHONE, "server": framing_server},
        rule="jacks-stay",
        console=False,
    )
    table_id = table.api_path.rsplit("/", 1)[1]
    forehand = table.pages[table.seat_of("forehand")]
    with in_a_call(forehand, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
        expect_the_skat_off_every_waited_key(page, frame, shots_in(output_path), "pushing")
    assert page_errors == []


def test_the_keys_of_a_free_chair_leave_the_waiting_plaque_and_the_plates_free(
    open_person: Callable[..., Page],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
    output_path: str,
) -> None:
    shots = shots_in(output_path)
    # A person who may call agents has both keys under a free chair.
    owner = open_person(server=framing_server, username=f"felix-{uuid.uuid4().hex[:8]}", groups=(A_CALLERS_GROUP,))
    table_id = table_id_of(open_new_table(owner, framing_server))
    with in_a_call(owner, browser_coverage, framing_server, table_id, page_errors) as (page, frame):
        expect(frame.locator(".plaque")).to_be_visible()
        expect(frame.locator(".free-act.call-agent").first).to_be_visible()
        for width, height in at_every_size(page, frame):
            page.screenshot(path=shots / f"waiting-{width}x{height}.png")
            assert covered_by(frame, ".plaque-row > *", (".chair .free-act", ".chair .card")) == [], f"{width}x{height}"
            assert covered_by(frame, ".chair .card", (".chair .free-act",)) == [], f"{width}x{height}"
    assert page_errors == []


def test_a_bid_and_a_hold_move_no_window_and_post_no_seats(
    open_person: Callable[..., Page],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
) -> None:
    table: BiddingTable = dealt_table(open_person, framing_server, page_errors, {**PHONE, "server": framing_server})
    with in_a_call(table.middlehand, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
        place_every_seat(page)
        frame.evaluate(TWO_FRAMES)
        posted = page.evaluate("messages.filter((message) => message.type === 'seats').length")
        boxes = window_boxes(frame)

        step(table.middlehand, table, AuctionAction.BID, VALID_BIDS[0])
        expect(frame.locator(".bubble")).to_have_count(1)
        frame.evaluate(TWO_FRAMES)
        assert window_boxes(frame) == boxes
        step(table.forehand, table, AuctionAction.HOLD)
        expect(frame.locator(".bubble")).to_have_count(2)
        frame.evaluate(TWO_FRAMES)

        assert window_boxes(frame) == boxes
        assert page.evaluate("messages.filter((message) => message.type === 'seats').length") == posted
    assert page_errors == []


def test_a_first_trick_moves_no_window_of_the_frame_that_has_its_taker_at_the_far_right(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
) -> None:
    table = deal_long_named_table(open_person, framing_server, member_of, page_errors, DeclaringTable)
    table_id = table.declaring.table_id
    with ExitStack() as calls:
        frames = {
            seat: calls.enter_context(in_a_call(person, browser_coverage, framing_server, table_id, page_errors))[1]
            for seat, person in table.pages.items()
        }
        boxes = {}
        for seat, frame in frames.items():
            frame.evaluate(TWO_FRAMES)
            boxes[seat] = window_boxes(frame)

        table.play_out(THREE_CHAIRS)
        # Each viewer sees the next seat at the far left and the one after it at the far right.
        viewer = table.turn_seat() % THREE_CHAIRS + 1
        expect(frames[viewer].locator(".chair[data-place='right'] .pile i").first).to_be_visible()
        frames[viewer].evaluate(TWO_FRAMES)

        assert window_boxes(frames[viewer]) == boxes[viewer]
    assert page_errors == []


def test_a_window_on_a_large_screen_stays_low_enough_to_jolt(
    open_person: Callable[..., Page],
    framing_server: RunningServer,
    browser_coverage: BrowserCoverage,
    page_errors: list[str],
) -> None:
    table = dealt_table(open_person, framing_server, page_errors, {**PHONE, "server": framing_server})
    with in_a_call(table.middlehand, browser_coverage, framing_server, table.id, page_errors) as (page, frame):
        for width, height in LARGE_SCREENS:
            page.set_viewport_size({"width": width, "height": height})
            frame.evaluate(TWO_FRAMES)
            tallest = max(box["height"] for box in window_boxes(frame) if box is not None)
            assert tallest <= TALLEST_WINDOW, f"{width}x{height}"
    assert page_errors == []


@pytest.mark.parametrize("form_factor", FORM_FACTORS)
def test_the_own_portrait_keeps_its_box_outside_a_frame_as_the_turn_comes_and_goes(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    person = table.middlehand
    own = person.locator(".chair[data-place='near']")
    portrait = own.locator(":scope > .portrait")
    expect(own).to_have_attribute("data-turn", "true")
    box = portrait.bounding_box()

    step(table.middlehand, table, AuctionAction.BID, VALID_BIDS[0])
    expect(own).to_have_attribute("data-turn", "false")
    assert portrait.bounding_box() == box
    step(table.forehand, table, AuctionAction.HOLD)
    expect(own).to_have_attribute("data-turn", "true")
    assert portrait.bounding_box() == box
    assert page_errors == []
