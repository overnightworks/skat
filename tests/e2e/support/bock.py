import json
from typing import TYPE_CHECKING, ClassVar

from playwright.sync_api import expect

from skat.engine.bidding import VALID_BIDS
from skat.web.auction import TABLE_AUCTION_BID_SUFFIX, TABLE_AUCTION_PASS_SUFFIX
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import DeclaringTable

if TYPE_CHECKING:
    from collections.abc import Mapping

BIDDING = text(SOURCE_LANGUAGE, "table.bidding")
PASSED_IN = text(SOURCE_LANGUAGE, "table.passedIn")


def passed_in_bock(overlap: str = "append") -> dict[str, object]:
    """The rule options of a Bock round that a passed-in hand starts; `overlap` is what a trigger does meeting one."""
    return {"bock": {"triggers": ["passed-in"], "overlap": overlap}}


class BockTable(DeclaringTable):
    """A table whose Bock rounds start with a passed-in hand, opened through the API.

    The first hands are passed in, so the table has a Bock round before the first game: the middlehand of the hand dealt
    after them bids the lowest value and declares. `counts` holds the games to come after each passed-in hand.
    """

    hands_passed_in = 1
    options: ClassVar[Mapping[str, object]] = passed_in_bock()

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
        self.step(seat_at["middlehand"], TABLE_AUCTION_BID_SUFFIX, value=VALID_BIDS[0])
        self.step(seat_at["forehand"], TABLE_AUCTION_PASS_SUFFIX)
        self.step(seat_at["rearhand"], TABLE_AUCTION_PASS_SUFFIX)

    def bock(self) -> dict[str, int]:
        return json.loads(self.sessions[1].get(self.api_path))["bock"]
