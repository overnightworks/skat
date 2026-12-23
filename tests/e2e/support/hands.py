import itertools
import json
from functools import partial
from typing import TYPE_CHECKING, Any, Literal

import pytest
from playwright.sync_api import expect

from skat.engine.cards import Card
from skat.engine.games import GameKind
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.ready import TABLE_READY_SUFFIX
from skat.web.seating import TABLE_STAND_SUFFIX
from skat.web.table_tokens import RANK_TOKENS, SUIT_TOKENS
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.declaring import DEFAULT_JOINERS, DEFAULT_OPENER, DeclaringStaging, DeclaringTable
from tests.e2e.support.looks import (
    CARD_FACES,
    CARD_IN_HAND,
    CARDS_DRAWN,
    CARDS_TO_PLAY_NOW,
    FELT_CARDS,
    FELT_FACES,
    LAST_TRICK_KEY,
    LAST_TRICK_PILE,
    OPEN_HAND_CARDS,
    OPEN_HANDS,
    OWN_CARDS,
    OWN_HAND,
    PILE_TRICKS,
    PILES,
    PLAQUE,
    PLAYABLE_CARDS,
    ROOM_IN_MOTION,
    STRIP_POINT,
    Look,
    Reader,
    on_its_look,
)
from tests.e2e.support.people import PERSON_ADDRESS_BASE, person_address_offsets
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.result_card import result_card
from tests.e2e.support.tables import expect_every_page_to_show_the_turn_at, expect_the_table_shown, own_seat

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from playwright.sync_api import Locator, Page

    from tests.e2e.support.looks import Scope
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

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

    def __init__(self, server: RunningServer, member: SignedInMember) -> None:
        super().__init__(server, member)
        self._address = str(PERSON_ADDRESS_BASE + next(person_address_offsets))

    def _headers(self) -> dict[str, str]:
        return {**super()._headers(), "x-forwarded-for": self._address}


class PlayingTable:
    """A declared game, named or already declared on the page: the forehand leads, and every card is read by API."""

    def __init__(self, declaring: DeclaringTable, game: str | None) -> None:
        self.declaring = declaring
        self.game = None if game is None else GameKind[game.upper()]
        declaring.sessions = {
            seat: AddressedSession(declaring.server, session.member) for seat, session in declaring.sessions.items()
        }
        self.skat_points = declaring.skat_points()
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
        expect_every_page_to_show_the_turn_at(self.everyone, self.seat_at["forehand"])

    def leave_the_last_trick_on_the_felt(self) -> None:
        leave_the_last_trick_on_the_felt(self.everyone)

    @staticmethod
    def seat_of(person: Page) -> int:
        return own_seat(person)

    def view(self, seat: int) -> dict[str, Any]:
        return self.declaring.view(seat)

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

    def _expect_the_result_shown(self, but_on: Page | None) -> None:
        """Until a page shows the result it still draws the running hand, where a key may take another tap."""
        for person in self.everyone:
            if person is not but_on:
                expect(result_card(person)).to_have_count(1)

    def play_out(self, cards: int, *, watched: Page | None = None) -> None:
        """Each seat on turn plays its first legal card, two requests a card.

        The thirtieth card ends the hand, and nothing is left to play; it returns once every page shows the result,
        but `watched`, whose arrival there the caller follows itself.
        """
        seat = self.turn_seat()
        for _ in range(cards):
            view = self.view(seat)
            legal = sorted((card["suit"], card["rank"]) for card in view["hand"]["playing"]["legal_cards"])
            hand = self._send(seat, view["version"], legal[0])["hand"]
            if hand is None:
                self._expect_the_result_shown(watched)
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

    def start_the_next_hand(self) -> None:
        """Everyone says „Weiter“, and the result leaves every page."""
        for seat in self.names:
            self.ready_through_the_api(seat)
        for person in self.everyone:
            expect(result_card(person)).to_have_count(0)

    def deal_the_next_game(self) -> PlayingTable:
        """The next hand, bid and declared as this one was."""
        self.start_the_next_hand()
        self.declaring.bid_the_next_hand()
        return self.declare_the_next_game()

    def declare_the_next_game(self) -> PlayingTable:
        """The hand bid after this one, declared as this one was."""
        assert self.game is not None, "a table whose game was declared on the page has no named game"
        return PlayingTable(self.declaring, self.game.name.lower())

    def play_until_the_declarer_takes_a_trick(self, *, at_most: int | None = None) -> int:
        """The declarer plays his strongest legal card and each opponent its weakest, until the hand ends or `at_most`
        cards were played.

        In a Null the declarer's first trick ends the hand; the cards played are returned. An ended hand is shown on
        every page, as after `play_out`.
        """
        played = 0
        while at_most is None or played < at_most:
            seat = self.turn_seat()
            legal = self.legal_cards(seat)
            card = (max if seat == self.declarer_seat else min)(sorted(legal), key=self._strength)
            played += 1
            if self._send(seat, self.view(seat)["version"], card)["hand"] is None:
                self._expect_the_result_shown(None)
                break
        return played

    def cards_that_follow(self, seat: int, lead: WireCard) -> set[WireCard]:
        """The cards `seat` holds of the playing suit of `lead`."""
        return {card for card in self.own_cards(seat) if self._playing_suit(card) == self._playing_suit(lead)}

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


class Staging(DeclaringStaging, total=False):
    """What a test names of the game it deals, beside what it names of the table."""

    game: str
    declaring: type[DeclaringTable]


def deal_playing_table(
    open_person: Callable[..., Page],
    server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
    *,
    console: bool = True,
    game: str = "kreuz",
    declaring: type[DeclaringTable] = DeclaringTable,
    joiners: tuple[str, str] = DEFAULT_JOINERS,
    opener_name: str = DEFAULT_OPENER,
    running_points: bool = False,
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
    return PlayingTable(table, game)


_SIDES: Mapping[Look, Mapping[Reader, Callable[..., Any]]] = {
    Look.TODAY: old_surface.READERS,
    Look.LAMPE: lampe.READERS,
}


def read(scope: Scope | Locator, *arguments: object, reader: Reader) -> Any:
    """The part `reader` names, read on `scope`'s own look; a look that does not name it does not draw it yet."""
    drawn = {look: side for look, side in _SIDES.items() if reader in side}
    return on_its_look(scope, reader.family, drawn)[reader](scope, *arguments)


strip_point: Callable[[Locator], dict[str, float]] = partial(read, reader=STRIP_POINT)
plaque_of: Callable[[Scope], Locator] = partial(read, reader=PLAQUE)
own_hand: Callable[[Scope], Locator] = partial(read, reader=OWN_HAND)
own_cards: Callable[[Scope], Locator] = partial(read, reader=OWN_CARDS)
playable_cards: Callable[[Scope], Locator] = partial(read, reader=PLAYABLE_CARDS)
cards_to_play_now: Callable[[Scope], Locator] = partial(read, reader=CARDS_TO_PLAY_NOW)
card_in_hand: Callable[[Page, WireCard], Locator] = partial(read, reader=CARD_IN_HAND)
drawn_cards_of: Callable[[Scope | Locator], list[WireCard]] = partial(read, reader=CARDS_DRAWN)
card_faces_of: Callable[[Scope | Locator], Locator] = partial(read, reader=CARD_FACES)
felt_cards: Callable[[Scope], Locator] = partial(read, reader=FELT_CARDS)
felt_faces: Callable[[Scope], Locator] = partial(read, reader=FELT_FACES)
pile_of: Callable[..., Locator] = partial(read, reader=PILES)
pile_tricks_of: Callable[..., Locator] = partial(read, reader=PILE_TRICKS)
room_in_motion: Callable[[Scope], Locator] = partial(read, reader=ROOM_IN_MOTION)
last_trick_key: Callable[[Scope], Locator] = partial(read, reader=LAST_TRICK_KEY)
last_trick_pile_of: Callable[..., Locator] = partial(read, reader=LAST_TRICK_PILE)
open_hands: Callable[[Scope | Locator], Locator] = partial(read, reader=OPEN_HANDS)
open_cards: Callable[[Scope | Locator], Locator] = partial(read, reader=OPEN_HAND_CARDS)


def own_card_keys(person: Page) -> Locator:
    """The own cards a person may tap: to pick them for the skat, or to play them."""
    return own_cards(person).get_by_role("button")


def card_posts(person: Page) -> list[str]:
    """The addresses of the card commands `person`'s page sends from now on, which the list fills as they go."""
    posts: list[str] = []
    person.on(
        "request",
        lambda request: posts.append(request.url) if request.url.endswith(TABLE_CARD_SUFFIX) else None,
    )
    return posts


def tap(card: Locator) -> None:
    card.click(position=strip_point(card))


def pressed_card(person: Page) -> Locator:
    """The card a first tap or key press lifted, or the card chosen ahead: while a game is played, only a card of the
    own hand is pressed."""
    return person.get_by_role("button", pressed=True)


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


def strip_of(card: Locator) -> tuple[float, float]:
    """The point of a card's visible strip, where a drag takes hold."""
    box = card.bounding_box()
    assert box is not None
    point = strip_point(card)
    return box["x"] + point["x"], box["y"] + point["y"]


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
