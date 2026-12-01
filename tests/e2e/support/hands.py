import itertools
import json
from typing import TYPE_CHECKING, Any, Literal

import pytest

from skat.engine.cards import Card
from skat.engine.games import GameKind
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.ready import TABLE_READY_SUFFIX
from skat.web.seating import TABLE_STAND_SUFFIX
from skat.web.tables import RANK_TOKENS, SUIT_TOKENS
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.declaring import DEFAULT_JOINERS, DEFAULT_OPENER, DeclaringTable
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.people import PERSON_ADDRESS_BASE, person_address_offsets
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.tables import expect_every_page_to_show_the_turn_at, expect_the_table_shown, own_seat

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from playwright.sync_api import Locator, Page

    from tests.e2e.support.looks import Scope
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

INSIDE_THE_VISIBLE_STRIP = old_surface.INSIDE_THE_VISIBLE_STRIP
WE = text(SOURCE_LANGUAGE, "play.sideUs")
THEY = text(SOURCE_LANGUAGE, "play.sideThem")
TURN_CHAIR = old_surface.TURN_CHAIR

command_numbers = itertools.count(1)

type WireCard = tuple[str, str]


def leave_the_last_trick_on_the_felt(pages: Iterable[Page]) -> None:
    """Every page asks for „liegen lassen“, so a finished trick lies until the next lead, as a reload shows it."""
    for person in pages:
        person.evaluate("localStorage.setItem('skat.settings', JSON.stringify({ lastTrick: 'stay' }))")
        person.reload()
        expect_the_table_shown(person)


class AddressedSession(RawSession):
    """A raw session from an address of its own, as a person behind a proxy: the server's budget is per address."""

    def __init__(self, server: RunningServer, member: SeededMember) -> None:
        super().__init__(server, member)
        self._address = str(PERSON_ADDRESS_BASE + next(person_address_offsets))

    def _headers(self) -> dict[str, str]:
        return {**super()._headers(), "x-forwarded-for": self._address}


class PlayingTable:
    """A declared game, named or already declared on the page: the forehand leads, and every card is read by API.

    `turn_shown` false leaves the lead's turn unawaited, for a first card that waits for a word on a look that puts
    nobody on turn then.
    """

    def __init__(self, declaring: DeclaringTable, game: str | None, *, turn_shown: bool = True) -> None:
        self.declaring = declaring
        self.game = None if game is None else GameKind[game.upper()]
        declaring.sessions = {
            seat: AddressedSession(declaring.server, session.member) for seat, session in declaring.sessions.items()
        }
        if game is not None:
            skat = declaring.skat()
            declaring.declare_through_the_api(action="take")
            declaring.declare_through_the_api(
                action="put_back", cards=[{"suit": suit, "rank": rank} for suit, rank in sorted(skat)]
            )
            declaring.declare_through_the_api(
                action="declare", game=game, hand=False, ouvert=False, announcement="none"
            )
        self.watcher = declaring.watcher
        self.declarer_seat = declaring.declarer_seat
        # The declarer's page comes first, then the others' in seat order.
        self.pages = dict(sorted(declaring.people.items(), key=lambda seated: seated[0] != self.declarer_seat))
        self.everyone = [*self.pages.values(), self.watcher]
        chairs = self.view(self.declarer_seat)["chairs"]
        self.names = {chair["seat"]: chair["occupant_name"] for chair in chairs}
        self.seat_at = {chair["hand"]["position"]: chair["seat"] for chair in chairs}
        if turn_shown:
            expect_every_page_to_show_the_turn_at(self.everyone, self.seat_at["forehand"])

    def leave_the_last_trick_on_the_felt(self) -> None:
        leave_the_last_trick_on_the_felt(self.everyone)

    @staticmethod
    def seat_of(person: Page) -> int:
        return own_seat(person)

    def view(self, seat: int) -> dict[str, Any]:
        return json.loads(self.declaring.sessions[seat].get(self.declaring.api_path))

    def playing(self) -> dict[str, Any]:
        return self.view(self.declarer_seat)["hand"]["playing"]

    def turn_seat(self) -> int:
        return self.playing()["turn_seat"]

    def own_cards(self, seat: int) -> list[WireCard]:
        return [(card["suit"], card["rank"]) for card in self.view(seat)["hand"]["own_cards"]]

    def legal_cards(self, seat: int) -> set[WireCard]:
        return {(card["suit"], card["rank"]) for card in self.view(seat)["hand"]["playing"]["legal_cards"]}

    def led_card(self) -> WireCard:
        led = self.playing()["current_trick"][0]["card"]
        return led["suit"], led["rank"]

    def _send(self, seat: int, version: int, card: WireCard) -> dict[str, Any]:
        suit, rank = card
        command_id = f"playing-card-{next(command_numbers):04d}"
        body = {"command_id": command_id, "version": version, "suit": suit, "rank": rank}
        return json.loads(self.declaring.sessions[seat].post(f"{self.declaring.api_path}{TABLE_CARD_SUFFIX}", body))

    def play_through_the_api(self, card: WireCard) -> None:
        view = self.view(self.declarer_seat)
        self._send(view["hand"]["playing"]["turn_seat"], view["version"], card)

    def play_out(self, cards: int) -> None:
        """Each seat on turn plays its first legal card, two requests a card.

        The thirtieth card ends the hand, and nothing is left to play.
        """
        seat = self.turn_seat()
        for _ in range(cards):
            view = self.view(seat)
            legal = sorted((card["suit"], card["rank"]) for card in view["hand"]["playing"]["legal_cards"])
            hand = self._send(seat, view["version"], legal[0])["hand"]
            if hand is None:
                return
            seat = hand["playing"]["turn_seat"]

    def stand_up_through_the_api(self, seat: int) -> None:
        """The seat's person leaves the running hand, which opens the chair and makes the hand wait."""
        command_id = f"playing-stand-{next(command_numbers):04d}"
        self.declaring.sessions[seat].post(f"{self.declaring.api_path}{TABLE_STAND_SUFFIX}", {"command_id": command_id})

    def result(self) -> dict[str, Any]:
        return self.view(self.declarer_seat)["result"]

    def ready_through_the_api(self, seat: int) -> None:
        """„Weiter“ for the result the seat's own view shows."""
        command_id = f"playing-ready-{next(command_numbers):04d}"
        body = {
            "command_id": command_id,
            "ordinal": self.view(seat)["result"]["ordinal"],
            "series": self.view(seat)["series"]["number"],
        }
        self.declaring.sessions[seat].post(f"{self.declaring.api_path}{TABLE_READY_SUFFIX}", body)

    def play_until_the_declarer_takes_a_trick(self) -> int:
        """The declarer plays his strongest legal card and each opponent its weakest, until the hand ends.

        In a Null the declarer's first trick ends the hand; the cards played until then are returned.
        """
        played = 0
        while True:
            seat = self.turn_seat()
            legal = self.legal_cards(seat)
            card = (max if seat == self.declarer_seat else min)(sorted(legal), key=self._strength)
            played += 1
            if self._send(seat, self.view(seat)["version"], card)["hand"] is None:
                return played

    def a_lead_the_middlehand_must_follow(self) -> WireCard:
        """A forehand card whose playing suit the middlehand holds beside another (Kreuz: jacks and Kreuz are trump)."""
        held = {self._playing_suit(card) for card in self.own_cards(self.seat_at["middlehand"])}
        for card in self.own_cards(self.seat_at["forehand"]):
            if self._playing_suit(card) in held and len(held) > 1:
                return card
        pytest.fail("the deal gave the forehand no suit the middlehand must follow")

    def _playing_suit(self, card: WireCard) -> object:
        return self._named_game().playing_suit(_engine_card(card))

    def _strength(self, card: WireCard) -> int:
        return self._named_game().strength(_engine_card(card))

    def _named_game(self) -> GameKind:
        assert self.game is not None, "a table whose game was declared on the page has no named game"
        return self.game


def _engine_card(card: WireCard) -> Card:
    suits = {token: suit for suit, token in SUIT_TOKENS.items()}
    ranks = {token: rank for rank, token in RANK_TOKENS.items()}
    return Card(suits[card[0]], ranks[card[1]])


def deal_playing_table(
    open_person: Callable[..., Page],
    server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
    *,
    console: bool = True,
    game: str = "kreuz",
    declaring: type[DeclaringTable] = DeclaringTable,
    joiners: tuple[str, str] = DEFAULT_JOINERS,
    opener_name: str = DEFAULT_OPENER,
    running_points: bool = False,
    turn_shown: bool = True,
) -> PlayingTable:
    table = declaring(
        open_person,
        server,
        member_of,
        page_errors,
        form_factor,
        console=console,
        joiners=joiners,
        opener_name=opener_name,
        running_points=running_points,
    )
    return PlayingTable(table, game, turn_shown=turn_shown)


def tap(card: Locator) -> None:
    card.click(position=INSIDE_THE_VISIBLE_STRIP)


def plaque_of(scope: Scope) -> Locator:
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.plaque, Look.LAMPE: lampe.plaque})(scope)


def own_hand(scope: Scope) -> Locator:
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.own_hand, Look.LAMPE: lampe.own_hand})(scope)


def own_cards(scope: Scope) -> Locator:
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.own_cards, Look.LAMPE: lampe.own_cards})(scope)


def playable_cards(scope: Scope) -> Locator:
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.playable_cards, Look.LAMPE: lampe.playable_cards})(
        scope
    )


def card_in_hand(person: Page, card: WireCard) -> Locator:
    suit, rank = card
    return on_its_look(person, Family.HAND, {Look.TODAY: old_surface.card_in_hand})(person, suit, rank)


def card_faces_of(scope: Scope | Locator) -> Locator:
    """The card faces in `scope`, which both looks draw with the one card component."""
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.card_faces, Look.LAMPE: old_surface.card_faces})(
        scope
    )


def drawn_cards_of(scope: Scope | Locator) -> list[WireCard]:
    """The suit and rank of each card face in `scope`, in the order the page draws them."""
    drawn = card_faces_of(scope).evaluate_all("(faces) => faces.map((face) => [face.dataset.suit, face.dataset.rank])")
    return [(suit, rank) for suit, rank in drawn]


def faces_of(scope: Scope | Locator) -> set[WireCard]:
    return set(drawn_cards_of(scope))


def expect_the_own_hand_inside_the_frame(scope: Scope) -> None:
    """What a person sees of the own hand lies inside the frame, so no scroll is needed to reach it."""
    assert own_hand(scope).evaluate(
        """element => {
            const box = element.getBoundingClientRect();
            return box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight;
        }"""
    )


def felt_cards(scope: Scope) -> Locator:
    return on_its_look(scope, Family.TRICK, {Look.TODAY: old_surface.felt_cards})(scope)


def pile_of(scope: Scope, seat: int | None = None) -> Locator:
    """The pile of the chair at `seat`, or every pile."""
    return on_its_look(scope, Family.TRICK, {Look.TODAY: old_surface.pile})(scope, seat)


def pile_tricks_of(scope: Scope, seat: int) -> Locator:
    return on_its_look(scope, Family.TRICK, {Look.TODAY: old_surface.pile_tricks})(scope, seat)


def room_in_motion(scope: Scope) -> Locator:
    return on_its_look(scope, Family.TRICK, {Look.TODAY: old_surface.room_in_motion})(scope)


def open_hands(scope: Scope | Locator) -> Locator:
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.open_hands})(scope)


def open_cards(scope: Scope | Locator) -> Locator:
    return on_its_look(scope, Family.HAND, {Look.TODAY: old_surface.open_cards})(scope)


def strip_of(card: Locator) -> tuple[float, float]:
    """The point of a card's visible strip, where a drag takes hold."""
    box = card.bounding_box()
    assert box is not None
    return box["x"] + INSIDE_THE_VISIBLE_STRIP["x"], box["y"] + INSIDE_THE_VISIBLE_STRIP["y"]


def height_of(card: Locator) -> float:
    box = card.bounding_box()
    assert box is not None
    return box["height"]


FIRST_FINGER = 0
SECOND_FINGER = 1


class Pointer:
    """A finger or a mouse pressed on a page, moved in steps and let go."""

    STEPS = 6

    def __init__(self, person: Page, *, touch: bool) -> None:
        self.person = person
        self.touch = touch
        self.cdp = person.context.new_cdp_session(person) if touch else None
        self.at = (0.0, 0.0)
        self.button: Literal["left", "right"] = "left"
        self.second: tuple[float, float] | None = None

    def _touch_event(self, kind: str, points: dict[int, tuple[float, float]]) -> None:
        assert self.cdp is not None
        self.cdp.send(
            "Input.dispatchTouchEvent",
            {"type": kind, "touchPoints": [{"x": x, "y": y, "id": finger} for finger, (x, y) in points.items()]},
        )

    def press(self, x: float, y: float, *, button: Literal["left", "right"] = "left") -> None:
        self.at = (x, y)
        self.button = button
        if self.touch:
            self._touch_event("touchStart", {FIRST_FINGER: self.at})
        else:
            self.person.mouse.move(x, y)
            self.person.mouse.down(button=button)

    def press_second_finger(self, x: float, y: float) -> None:
        self.second = (x, y)
        self._touch_event("touchStart", {FIRST_FINGER: self.at, SECOND_FINGER: self.second})

    def move_second_finger_by(self, dy: float) -> None:
        assert self.second is not None
        x, y = self.second
        for step in range(1, self.STEPS + 1):
            self._touch_event("touchMove", {FIRST_FINGER: self.at, SECOND_FINGER: (x, y + dy * step / self.STEPS)})
        self.second = (x, y + dy)

    def lift_second_finger(self) -> None:
        assert self.second is not None
        self._touch_event("touchEnd", {SECOND_FINGER: self.second})
        self.second = None

    def move_by(self, dx: float, dy: float) -> None:
        x, y = self.at
        for step in range(1, self.STEPS + 1):
            point = (x + dx * step / self.STEPS, y + dy * step / self.STEPS)
            if self.touch:
                self._touch_event("touchMove", {FIRST_FINGER: point})
            else:
                self.person.mouse.move(*point)
        self.at = (x + dx, y + dy)

    def release(self) -> None:
        if self.touch:
            self._touch_event("touchEnd", {})
        else:
            self.person.mouse.up(button=self.button)

    def cancel(self) -> None:
        assert self.touch
        self._touch_event("touchCancel", {})
