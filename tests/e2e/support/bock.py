import json
from typing import TYPE_CHECKING, Any, ClassVar

from playwright.sync_api import expect

from skat.engine.bidding import VALID_BIDS
from skat.web.auction import TABLE_AUCTION_PASS_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import DeclaringTable, bids, passes
from tests.e2e.support.ramsch import RAMSCH_OPTIONS, RamschTable
from tests.e2e.support.result_card import CARD

if TYPE_CHECKING:
    from collections.abc import Mapping

    from tests.e2e.support.declaring import AuctionCall

BIDDING = text(SOURCE_LANGUAGE, "table.bidding")
PASSED_IN = text(SOURCE_LANGUAGE, "table.passedIn")


def passed_in_bock(overlap: str = "append") -> dict[str, object]:
    """The rule options of a Bock round that a passed-in hand starts; `overlap` is what a trigger does meeting one."""
    return {"bock": {"triggers": ["passed-in"], "overlap": overlap}}


class BockTable(DeclaringTable):
    """A table whose Bock rounds start with a passed-in hand, opened through the API.

    The first hands are passed in, so the table has a Bock round before the first game: the middlehand of the hand dealt
    after them wins the auction of `auction`. `counts` holds the games to come after each passed-in hand.
    """

    hands_passed_in = 1
    options: ClassVar[Mapping[str, object]] = passed_in_bock()
    auction: ClassVar[tuple[AuctionCall, ...]] = (
        bids("middlehand", VALID_BIDS[0]),
        passes("forehand"),
        passes("rearhand"),
    )

    def _win_the_auction(self, seat_at: dict[str, int]) -> None:
        self.counts: list[int] = []
        for _ in range(self.hands_passed_in):
            for position in ("middlehand", "rearhand", "forehand"):
                self.step(seat_at[position], TABLE_AUCTION_PASS_SUFFIX)
            expect(self.watcher.get_by_text(PASSED_IN, exact=True)).to_be_visible()
            expect(self.watcher.get_by_text(BIDDING, exact=True)).to_be_visible()
            seat_at = self._seat_at()
            self.counts.append(self.bock()["games_left"])
        self._name_the_declarer(seat_at)
        super()._win_the_auction(seat_at)

    def bock(self) -> dict[str, int]:
        return json.loads(self.sessions[1].get(self.api_path))["bock"]


class BockRamschTable(RamschTable):
    """A Ramsch table whose first Ramsch starts a Bock round, so the second Ramsch is a Bock game."""

    options: ClassVar[dict[str, Any]] = {
        "ramsch": RAMSCH_OPTIONS,
        "bock": {"triggers": ["passed-in"], "overlap": "append"},
    }

    def deal_the_next_hand(self) -> None:
        self.ready_all()
        for person in self.everyone:
            expect(person.locator(CARD)).to_have_count(0)
        self.seat_at = {chair["hand"]["position"]: chair["seat"] for chair in self.view(1)["chairs"]}
