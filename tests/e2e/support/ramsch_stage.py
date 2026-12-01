import json
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from playwright.sync_api import Page, expect

from skat.web.auction import TABLE_AUCTION_PASS_SUFFIX
from skat.web.mcp import AUCTION_PASS_TOOL, SIT_DOWN_TOOL
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.pushing import TABLE_PUSHING_PUSH_SUFFIX, TABLE_PUSHING_PUT_BACK_SUFFIX, TABLE_PUSHING_TAKE_SUFFIX
from skat.web.tables import TABLE_PAGE_PREFIX, TABLE_STAND_SUFFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support import lampe, old_surface
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.call_frame import assert_page_fits_its_width
from tests.e2e.support.hands import AddressedSession
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.tables import (
    chair_of,
    expect_every_page_to_show_the_turn_at,
    expect_the_table_shown,
    expect_the_turn_at,
    sit_through_the_api,
    turn_chair_of,
    watch,
)
from tests.support.signed_in import account_of, seed_member

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Locator

    from tests.e2e.support.people import McpAgent
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

PLAQUE = old_surface.RAMSCH_PLAQUE
TURN_CHAIR = old_surface.TURN_CHAIR
BUBBLE = old_surface.PUSH_BUBBLE
BIDDING = text(SOURCE_LANGUAGE, "table.bidding")
AGENT_SEAT = 3
SEATING_ORDER = ("forehand", "middlehand", "rearhand")
TWO_LINES = 2


def pushes(count: int) -> str:
    return text(SOURCE_LANGUAGE, "table.pushCount", count=count)


def factor(value: int) -> str:
    return text(SOURCE_LANGUAGE, "table.pushFactor", factor=str(value))


def ramsch_plaque_of(person: Page) -> Locator:
    """The plaque of the Ramsch's pushing and play."""
    return on_its_look(person, Family.DECLARING, {Look.TODAY: old_surface.ramsch_plaque, Look.LAMPE: lampe.plaque})(
        person
    )


def push_bubbles_of(person: Page) -> Locator:
    return on_its_look(person, Family.DECLARING, {Look.TODAY: old_surface.push_bubbles})(person)


def ramsch_options(rule: str, grand_hand: str) -> dict[str, Any]:
    return {
        "ramsch": {
            "occasion": "passed-in",
            "scoring": "points",
            "jungfrau": "doubles-loser",
            "durchmarsch": "wins-120",
            "pushing": {"rule": rule, "grand_hand": grand_hand},
        }
    }


class RamschStageTable:
    """A table with Ramsch and pushing opened through the API, three browsers at its chairs and one watching; the
    stage is stepped through the API and every page is read as a person reads it. With an agent, it sits at the third
    chair instead of the third person and passes through its tool.
    """

    def __init__(
        self,
        open_person: Callable[..., Page],
        server: RunningServer,
        member_of: Callable[[Page], SeededMember],
        page_errors: list[str],
        form_factor: dict[str, Any],
        *,
        rule: str,
        grand_hand: str = "off",
        agent: McpAgent | None = None,
        console: bool = True,
    ) -> None:
        self.agent = agent
        seated = ("anna", "ben") if agent else ("anna", "ben", "cleo")
        people = {
            username: record_page_errors(open_person(username=username, **form_factor), page_errors, console=console)
            for username in (*seated, "dora")
        }
        self.sessions = {
            seat: AddressedSession(server, member_of(people[username])) for seat, username in enumerate(seated, start=1)
        }
        if agent:
            agent.request("tools/list")
            account = account_of(server.stores, agent.subject)
            assert account is not None
            self.sessions[AGENT_SEAT] = AddressedSession(
                server, seed_member(server.stores, server.config, account=account)
            )
        created = self.sessions[1].post(
            TABLES_PATH,
            {"command_id": self._command(), "series_length": 36, "options": ramsch_options(rule, grand_hand)},
        )
        self.api_path = f"{TABLES_PATH}/{json.loads(created)['id']}"
        page_path = f"{TABLE_PAGE_PREFIX}{self.api_path.removeprefix(TABLES_PATH + '/')}"
        for person in people.values():
            watch(person, server, page_path)
        # The sit that fills the third chair deals.
        for seat, username in enumerate(seated[1:], start=2):
            sit_through_the_api(people[username], server, page_path, seat)
        if agent:
            self._seat_agent(agent)
        self.pages = {seat: people[username] for seat, username in enumerate(seated, start=1)}
        self.watcher = people["dora"]
        self.everyone = [*self.pages.values(), self.watcher]
        view = self.view(1)
        expect_every_page_to_show_the_turn_at(self.everyone, view["hand"]["auction"]["turn_seat"])
        chairs = view["chairs"]
        self.seat_at = {chair["hand"]["position"]: chair["seat"] for chair in chairs}
        self.names = {chair["seat"]: chair["occupant_name"] for chair in chairs}
        for position in ("middlehand", "rearhand", "forehand"):
            self.step(self.seat_at[position], TABLE_AUCTION_PASS_SUFFIX)
        # The last pass leaves the turn where it was, with the forehand, so the pushing's plaque tells it was drawn.
        for person in self.everyone:
            expect(ramsch_plaque_of(person)).to_be_visible()

    def _seat_agent(self, agent: McpAgent) -> None:
        failed, reason = agent.call(
            SIT_DOWN_TOOL, table_id=self.api_path.rsplit("/", 1)[1], seat=AGENT_SEAT, command_id=self._command()
        )
        assert not failed, reason

    @staticmethod
    def _command() -> str:
        return f"ramsch-stage-{uuid4().hex}"

    # each scene reads through its own `sessions` and `api_path`
    def view(self, seat: int) -> dict[str, Any]:
        return json.loads(self.sessions[seat].get(self.api_path))

    def step(self, seat: int, suffix: str, **fields: object) -> None:
        version = self.view(seat)["version"]
        if self.agent and seat == AGENT_SEAT:
            assert suffix == TABLE_AUCTION_PASS_SUFFIX
            failed, text = self.agent.call(
                AUCTION_PASS_TOOL, table_id=self.api_path.rsplit("/", 1)[1], command_id=self._command(), version=version
            )
            assert not failed, text
            return
        self.sessions[seat].post(
            f"{self.api_path}{suffix}", {"command_id": self._command(), "version": version, **fields}
        )

    def seat_of(self, position: str) -> int:
        return self.seat_at[position]

    def name_of(self, position: str) -> str:
        return self.names[self.seat_of(position)]

    def push(self, position: str) -> None:
        self.step(self.seat_of(position), TABLE_PUSHING_PUSH_SUFFIX)

    def push_until_the_agent_is_on_turn(self) -> str:
        agent_position = next(position for position in SEATING_ORDER if self.seat_of(position) == AGENT_SEAT)
        for position in SEATING_ORDER[: SEATING_ORDER.index(agent_position)]:
            self.push(position)
        return agent_position

    def take(self, position: str) -> None:
        self.step(self.seat_of(position), TABLE_PUSHING_TAKE_SUFFIX)

    def put_back_two_cards_that_are_no_jack(self, position: str) -> None:
        seat = self.seat_of(position)
        held = self.view(seat)["hand"]["own_cards"]
        self.step(seat, TABLE_PUSHING_PUT_BACK_SUFFIX, cards=[card for card in held if card["rank"] != "jack"][:2])

    def lead_a_card(self, position: str) -> None:
        seat = self.seat_of(position)
        card = self.view(seat)["hand"]["playing"]["legal_cards"][0]
        self.step(seat, TABLE_CARD_SUFFIX, suit=card["suit"], rank=card["rank"])

    def play_the_first_card_after_two_pushes(self) -> None:
        """Forehand and middlehand push, rearhand takes the skat and puts two cards back, and forehand leads."""
        self.push("forehand")
        self.push("middlehand")
        self.take("rearhand")
        self.put_back_two_cards_that_are_no_jack("rearhand")
        self.lead_a_card("forehand")

    def stand_up(self, position: str) -> None:
        self.sessions[self.seat_of(position)].post(
            f"{self.api_path}{TABLE_STAND_SUFFIX}", {"command_id": self._command()}
        )

    def reload_everyone(self) -> None:
        for person in self.everyone:
            person.reload()
            expect_the_table_shown(person)

    def chair(self, person: Page, position: str) -> Locator:
        return chair_of(person, self.seat_of(position))

    def expect_the_turn_at(self, position: str) -> None:
        for person in self.everyone:
            expect(turn_chair_of(person)).to_have_count(1)
            expect_the_turn_at(person, self.seat_of(position))

    def expect_nothing_to_overflow(self, people: list[Page] | None = None) -> None:
        for person in self.everyone if people is None else people:
            assert_page_fits_its_width(person)
            plaque = ramsch_plaque_of(person).bounding_box()
            viewport = person.viewport_size
            assert plaque is not None
            assert viewport is not None
            assert plaque["x"] >= 0
            assert plaque["x"] + plaque["width"] <= viewport["width"]
            for bubble in push_bubbles_of(person).all():
                box = bubble.bounding_box()
                assert box is not None
                assert box["x"] >= 0
                assert box["x"] + box["width"] <= viewport["width"]

    def expect_the_push_bubble_to_overlap_no_other_bubble_or_key(self) -> None:
        for person in self.everyone:
            expect(push_bubbles_of(person)).to_have_count(1)
            assert (
                on_its_look(person, Family.DECLARING, {Look.TODAY: old_surface.covered_by_the_push_bubble})(person)
                == []
            )

    def expect_the_plaque_lines_to_read_alike(self, people: list[Page]) -> None:
        for person in people:
            lines = on_its_look(person, Family.DECLARING, {Look.TODAY: old_surface.ramsch_plaque_lines})(person)
            sizes = lines.evaluate_all("lines => lines.map(line => getComputedStyle(line).fontSize)")
            assert len(sizes) >= TWO_LINES
            assert len(set(sizes)) == 1


def deal(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
    rule: str = "jacks-stay",
    grand_hand: str = "off",
    *,
    console: bool = True,
) -> RamschStageTable:
    return RamschStageTable(
        open_person,
        e2e_server,
        member_of,
        page_errors,
        form_factor,
        rule=rule,
        grand_hand=grand_hand,
        console=console,
    )
