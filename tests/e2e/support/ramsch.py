import itertools
import json
from typing import TYPE_CHECKING, Any, ClassVar

from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschScoring
from skat.table.records import SERIES_LENGTH_MIN, RamschOccasion
from skat.web.auction import TABLE_AUCTION_PASS_SUFFIX
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.ready import TABLE_READY_SUFFIX
from skat.web.series_end import TABLE_SERIES_END_AGREE_SUFFIX
from skat.web.tables import TABLE_PAGE_PREFIX, TABLES_PATH
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.hands import AddressedSession
from tests.e2e.support.raw_http import TableViews
from tests.e2e.support.tables import expect_every_page_to_show_the_turn_at, sit_through_the_api, watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

RAMSCH_OPTIONS = {
    "occasion": RamschOccasion.PASSED_IN,
    "scoring": RamschScoring.POINTS,
    "jungfrau": JungfrauRule.DOUBLES_LOSER,
    "durchmarsch": DurchmarschRule.WINS_120,
}
PASSING_ORDER = ("middlehand", "rearhand", "forehand")
command_numbers = itertools.count(1)


class RamschTable(TableViews):
    """Three people at a table that plays Ramsch for a hand all pass, and a watcher; every step goes through the API.

    With `dealt` false only the table's opener sits, so no game is dealt yet.
    """

    options: ClassVar[dict[str, Any]] = {"ramsch": RAMSCH_OPTIONS}

    def __init__(
        self,
        open_person: Callable[..., Page],
        server: RunningServer,
        member_of: Callable[[Page], SignedInMember],
        page_errors: list[str],
        form_factor: dict[str, Any],
        *,
        console: bool = True,
        dealt: bool = True,
    ) -> None:
        people = {
            username: record_page_errors(open_person(username=username, **form_factor), page_errors, console=console)
            for username in ("anna", "ben", "cleo", "dora")
        }
        sessions = [AddressedSession(server, member_of(person)) for person in people.values()]
        opened = json.loads(
            sessions[0].post(
                TABLES_PATH,
                {
                    "command_id": self._command_id(),
                    "series_length": SERIES_LENGTH_MIN,
                    "options": self.options,
                },
            )
        )
        self.api_path = f"{TABLES_PATH}/{opened['id']}"
        path = f"{TABLE_PAGE_PREFIX}{opened['id']}"
        for person in people.values():
            watch(person, server, path)
        self.sessions = dict(enumerate(sessions[:3], start=1))
        self.pages = dict(enumerate(list(people.values())[:3], start=1))
        self.watcher = people["dora"]
        self.everyone = list(people.values())
        if not dealt:
            return
        # The sit that fills the third chair deals.
        for seat, username in ((2, "ben"), (3, "cleo")):
            sit_through_the_api(people[username], server, path, seat)
        view = self.view(1)
        expect_every_page_to_show_the_turn_at(self.everyone, view["hand"]["auction"]["turn_seat"])
        chairs = view["chairs"]
        self.names = {chair["seat"]: chair["occupant_name"] for chair in chairs}
        self.seat_at = {chair["hand"]["position"]: chair["seat"] for chair in chairs}

    @staticmethod
    def _command_id() -> str:
        return f"ramsch-result-{next(command_numbers):04d}"

    def pass_all(self) -> None:
        """The three seats pass in the order of the hand dealt now, whose positions turn with each dealer."""
        positions = {chair["hand"]["position"]: chair["seat"] for chair in self.view(1)["chairs"]}
        for position in PASSING_ORDER:
            seat = positions[position]
            self.sessions[seat].post(
                f"{self.api_path}{TABLE_AUCTION_PASS_SUFFIX}",
                {"command_id": self._command_id(), "version": self.view(seat)["version"]},
            )

    def ready_all(self) -> None:
        """„Weiter“ of every seat for the result its own view shows."""
        for seat, session in self.sessions.items():
            view = self.view(seat)
            body = {
                "command_id": self._command_id(),
                "ordinal": view["result"]["ordinal"],
                "series": view["series"]["number"],
            }
            session.post(f"{self.api_path}{TABLE_READY_SUFFIX}", body)

    def end_the_series(self) -> None:
        """The first seat proposes the end of the series, the other two agree, and the standings stand."""
        for session in self.sessions.values():
            session.post(f"{self.api_path}{TABLE_SERIES_END_AGREE_SUFFIX}", {"command_id": self._command_id()})

    def play_out(self) -> None:
        """Each seat on turn plays its first legal card until the last card of the tenth trick ends the Ramsch."""
        seat = self.view(1)["hand"]["playing"]["turn_seat"]
        while True:
            view = self.view(seat)
            card = min((card["suit"], card["rank"]) for card in view["hand"]["playing"]["legal_cards"])
            hand = json.loads(
                self.sessions[seat].post(
                    f"{self.api_path}{TABLE_CARD_SUFFIX}",
                    {
                        "command_id": self._command_id(),
                        "version": view["version"],
                        "suit": card[0],
                        "rank": card[1],
                    },
                )
            )["hand"]
            if hand is None:
                return
            seat = hand["playing"]["turn_seat"]

    def result(self) -> dict[str, Any]:
        return self.view(1)["result"]
