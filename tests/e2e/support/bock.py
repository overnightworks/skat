import json
import uuid
from typing import TYPE_CHECKING, Any, ClassVar

from playwright.sync_api import Page, expect

from skat.engine.bidding import VALID_BIDS
from skat.web.auction import TABLE_AUCTION_BID_SUFFIX, TABLE_AUCTION_PASS_SUFFIX
from skat.web.tables import TABLE_PAGE_PREFIX, TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import DeclaringTable
from tests.e2e.support.tables import watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

BIDDING = text(SOURCE_LANGUAGE, "table.bidding")
PASSED_IN = text(SOURCE_LANGUAGE, "table.passedIn")


class BockTable(DeclaringTable):
    """A table whose Bock rounds start with a passed-in hand, opened through the API.

    The first hands are passed in, so the table has a Bock round before the first game: the middlehand of the hand dealt
    after them bids the lowest value and declares. `counts` holds the games to come after each passed-in hand.
    """

    hands_passed_in = 1
    overlap = "append"
    other_options: ClassVar[dict[str, Any]] = {}

    def _open_table(
        self,
        opener: Page,
        server: RunningServer,
        member_of: Callable[[Page], SeededMember],
        *,
        running_points: bool,
    ) -> str:
        del member_of, running_points
        options = {"bock": {"triggers": ["passed-in"], "overlap": self.overlap}, **self.other_options}
        answer = opener.request.post(
            f"{server.base_url}{TABLES_PATH}",
            data={"command_id": uuid.uuid4().hex, "series_length": 36, "options": options},
            headers={"Origin": server.base_url},
        )
        assert answer.ok, answer.text()
        path = f"{TABLE_PAGE_PREFIX}{answer.json()['id']}"
        watch(opener, server, path)
        return path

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
