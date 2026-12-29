"""Three people at a dealt table in its auction with a watcher beside them, and the bid bar as a test reaches it."""

import uuid
from dataclasses import dataclass
from http import HTTPMethod
from typing import TYPE_CHECKING, Any

from playwright.sync_api import Locator, Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.table.auction import AuctionAction
from skat.table.look_ids import DEFAULT_TABLE_STYLE
from skat.web.auction import (
    TABLE_AUCTION_BID_SUFFIX,
    TABLE_AUCTION_HOLD_SUFFIX,
    TABLE_AUCTION_PASS_SUFFIX,
    TABLE_AUCTION_PLAN_SUFFIX,
    TABLE_AUCTION_PLAY_SUFFIX,
)
from skat.web.declaration_tokens import GameToken
from skat.web.tables import TABLES_PATH, PlanKind
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.browser import record_page_errors, request_from_server
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.style import give_the_table_its_style
from tests.e2e.support.tables import (
    expect_every_page_to_show_the_turn_at,
    open_new_table,
    sit_through_the_api,
    table_answer,
    table_id_of,
    watch,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable
    from types import ModuleType

    from skat.table.records import PlanMode
    from skat.web.words import Language
    from tests.e2e.support.looks import Scope
    from tests.e2e.support.server import RunningServer

PASS = text(SOURCE_LANGUAGE, "bid.pass")
UP_TO = text(SOURCE_LANGUAGE, "bid.upTo")
YOU = text(SOURCE_LANGUAGE, "table.sideYou")
SKAT_CARD = old_surface.SKAT_CARD
BAR = old_surface.BID_BAR
STEP_KEY = old_surface.BID_STEP_KEY
LIMIT_KEY = old_surface.BID_LIMIT_KEY


@dataclass(frozen=True)
class BiddingTable:
    server: RunningServer
    id: str
    forehand: Page
    middlehand: Page
    rearhand: Page
    watcher: Page

    @property
    def everyone(self) -> tuple[Page, ...]:
        return (self.forehand, self.middlehand, self.rearhand, self.watcher)

    def answer_to(self, person: Page) -> dict[str, Any]:
        return table_answer(person, self.server, self.id)


def position_of(person: Page, server: RunningServer, table_id: str) -> str:
    return next(
        chair["hand"]["position"] for chair in table_answer(person, server, table_id)["chairs"] if chair["is_mine"]
    )


def table_by_position(server: RunningServer, table_id: str, players: Iterable[Page], beside: Page) -> BiddingTable:
    """A dealt table as a test steps its auction: each of `players` at the position the server gives it, and `beside`
    as the page that looks on."""
    seated = {position_of(player, server, table_id): player for player in players}
    return BiddingTable(server, table_id, seated["forehand"], seated["middlehand"], seated["rearhand"], beside)


def duel_as_read_by(table: BiddingTable, page: Page, bidder: str, listener: str) -> str:
    """The line `page` reads out for who bids against whom, by position; a seat reads its own name as „Du“."""
    seated = {"forehand": table.forehand, "middlehand": table.middlehand, "rearhand": table.rearhand}
    names = {
        chair["hand"]["position"]: YOU if seated[chair["hand"]["position"]] is page else chair["occupant_name"]
        for chair in table.answer_to(page)["chairs"]
    }
    return text(SOURCE_LANGUAGE, "table.duel", bidder=names[bidder], listener=names[listener])


def dealt_table(
    open_person: Callable[..., Page],
    server: RunningServer,
    page_errors: list[str],
    form_factor: dict[str, Any],
    *,
    console: bool = True,
    style: str = DEFAULT_TABLE_STYLE,
    opener_name: str = "anna",
    joiners: tuple[str, str] = ("ben", "cleo"),
) -> BiddingTable:
    def person(username: str) -> Page:
        return record_page_errors(open_person(username=username, **form_factor), page_errors, console=console)

    opener = person(opener_name)
    path = open_new_table(opener, server)
    second, third, watcher = person(joiners[0]), person(joiners[1]), person("dora")
    for looker in (second, third, watcher):
        watch(looker, server, path)
    # The sit that fills the third chair deals.
    sit_through_the_api(second, server, path, 2)
    sit_through_the_api(third, server, path, 3)
    table_id = table_id_of(path)
    auction = table_answer(opener, server, table_id)
    everyone = (opener, second, third, watcher)
    expect_every_page_to_show_the_turn_at(everyone, auction["hand"]["auction"]["turn_seat"])
    give_the_table_its_style(opener, everyone, style)
    return table_by_position(server, table_id, (opener, second, third), watcher)


STEP_SUFFIXES = {
    AuctionAction.BID: TABLE_AUCTION_BID_SUFFIX,
    AuctionAction.HOLD: TABLE_AUCTION_HOLD_SUFFIX,
    AuctionAction.PASS: TABLE_AUCTION_PASS_SUFFIX,
    AuctionAction.PLAY: TABLE_AUCTION_PLAY_SUFFIX,
}


def send(person: Page, table: BiddingTable, suffix: str, payload: dict[str, Any], *, keyed: bool = True) -> None:
    """Post to the table behind the page; a route that takes a command gets it `keyed` with a command id."""
    response = request_from_server(
        person,
        f"{table.server.base_url}{TABLES_PATH}/{table.id}{suffix}",
        method=HTTPMethod.POST,
        data={"command_id": uuid.uuid4().hex, **payload} if keyed else payload,
        headers={"Origin": table.server.base_url},
    )
    assert response.ok, response.text()


def step(person: Page, table: BiddingTable, action: AuctionAction, value: int | None = None) -> None:
    """A step taken behind the page, as the player's other device would."""
    payload: dict[str, Any] = {"version": table.answer_to(person)["version"]}
    if value is not None:
        payload["value"] = value
    send(person, table, STEP_SUFFIXES[action], payload)


def limit_at(value: int, mode: PlanMode) -> dict[str, Any]:
    """A limit as the plan command and the owner's answer name it."""
    return {"kind": PlanKind.LIMIT.value, "value": value, "mode": mode.value}


def jump_to(value: int) -> dict[str, Any]:
    """A jump as the plan command names it."""
    return {"kind": PlanKind.JUMP.value, "value": value}


def plan_ahead(person: Page, table: BiddingTable, plan: dict[str, Any]) -> None:
    """A plan set behind the page, as the player's other device would."""
    send(person, table, TABLE_AUCTION_PLAN_SUFFIX, {"plan": plan})


def auction_of(person: Page, table: BiddingTable) -> dict[str, Any]:
    """The auction as `person`'s own answer tells it."""
    return table.answer_to(person)["hand"]["auction"]


def own_word(person: Page, table: BiddingTable) -> tuple[str, int | None]:
    """`person`'s last word in the auction, from their own answer."""
    answer = table.answer_to(person)
    seat = next(chair["seat"] for chair in answer["chairs"] if chair["is_mine"])
    word = next(word for word in answer["hand"]["auction"]["words"] if word["seat"] == seat)
    return word["action"], word["value"]


def own_steps(person: Page, table: BiddingTable) -> list[tuple[str, int | None]]:
    """Every word `person` said in the auction in the order said, from their own answer."""
    answer = table.answer_to(person)
    seat = next(chair["seat"] for chair in answer["chairs"] if chair["is_mine"])
    return [(word["action"], word["value"]) for word in answer["hand"]["auction"]["steps"] if word["seat"] == seat]


def own_plan(person: Page, table: BiddingTable) -> dict[str, Any] | None:
    """`person`'s plan for the auction, from their own answer."""
    return auction_of(person, table)["plan"]


_NO_SUIT_GAMES = {GameToken.GRAND, GameToken.NULL}


def own_values(person: Page, table: BiddingTable) -> list[int]:
    """The values `person`'s cards reach in the four suit games, lowest first, from their own answer: the deal is the
    server's."""
    reaches = auction_of(person, table)["hand_values"]
    return sorted({reached["value"] for reached in reaches if reached["game"] not in _NO_SUIT_GAMES})


def first_bid_above(value: int) -> int:
    return next(bid for bid in VALID_BIDS if bid > value)


def bid_readers(person: Scope) -> ModuleType:
    """The module whose readers tell the bid control of `person`'s look: today's chips and limit line, or the new look's
    scale, badge and three keys. Both have the same names."""
    return on_its_look(person, Family.AUCTION, {Look.TODAY: old_surface, Look.LAMPE: lampe})


def jump_readers(person: Scope) -> ModuleType:
    """The module whose readers tell the jump said ahead, which only the new look draws."""
    return on_its_look(person, Family.JUMP_AHEAD, {Look.LAMPE: lampe})


def on_the_scale(person: Page, value: int) -> Locator:
    scale = on_its_look(person, Family.AUCTION, {Look.TODAY: old_surface.bid_scale, Look.LAMPE: lampe.bid_scale})
    return scale(person).get_by_role("button", name=str(value), exact=True)


def pass_key(person: Page) -> Locator:
    return person.get_by_role("button", name=PASS, exact=True)


def pass_marks_of(person: Scope, seat: int | None = None) -> Locator:
    """The pass mark of the chair at `seat`, or of every chair."""
    return on_its_look(person, Family.AUCTION, {Look.TODAY: old_surface.pass_marks, Look.LAMPE: lampe.pass_marks})(
        person, seat
    )


PASS_SAID_READERS = {Look.TODAY: old_surface.expect_the_pass_said, Look.LAMPE: lampe.expect_the_pass_said}
BUBBLE_READERS = {Look.TODAY: old_surface.bubbles, Look.LAMPE: lampe.bubbles}


def expect_the_pass_said(person: Scope, seat: int) -> None:
    on_its_look(person, Family.AUCTION, PASS_SAID_READERS)(person, seat)


def bubble_of(person: Scope, seat: int) -> Locator:
    return on_its_look(person, Family.AUCTION, BUBBLE_READERS)(person, seat)


def word_said_by(person: Scope, seat: int | None = None) -> Locator:
    """The auction word the chair at `seat` says, or every chair says, in a page or a frame."""
    return on_its_look(person, Family.AUCTION, {Look.TODAY: old_surface.words_said, Look.LAMPE: lampe.words_said})(
        person, seat
    )


def chairs_out_of_the_auction(person: Scope) -> Locator:
    return on_its_look(person, Family.AUCTION, {Look.TODAY: old_surface.chairs_out, Look.LAMPE: lampe.chairs_out})(
        person
    )


def standing_bid_read_aloud(person: Scope) -> Locator:
    return on_its_look(
        person,
        Family.AUCTION,
        {Look.TODAY: old_surface.standing_bid_read_aloud, Look.LAMPE: lampe.standing_bid_read_aloud},
    )(person)


def passed_in_table(
    open_person: Callable[..., Page], e2e_server: RunningServer, page_errors: list[str], form_factor: dict[str, Any]
) -> BiddingTable:
    table = dealt_table(open_person, e2e_server, page_errors, form_factor)
    step(table.middlehand, table, AuctionAction.PASS)
    step(table.rearhand, table, AuctionAction.PASS)
    step(table.forehand, table, AuctionAction.PASS)
    return table


def next_dealer(table: BiddingTable) -> tuple[int, str]:
    answer = table.answer_to(table.watcher)
    seat = answer["passed_in"]["next_dealer_seat"]
    return seat, next(chair["occupant_name"] for chair in answer["chairs"] if chair["seat"] == seat)


def gives(name: str, language: Language = SOURCE_LANGUAGE) -> str:
    return text(language, "table.gives", name=name)


def bid_bar_of(person: Scope) -> Locator:
    return on_its_look(person, Family.AUCTION, {Look.TODAY: old_surface.bid_bar, Look.LAMPE: lampe.bid_bar})(person)


def assert_no_controls(person: Page) -> None:
    expect(bid_bar_of(person)).to_have_count(0)
    expect(pass_key(person)).to_have_count(0)
