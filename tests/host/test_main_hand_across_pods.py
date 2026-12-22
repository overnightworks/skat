"""Three members play one whole hand over two processes, one of which is stopped and started again mid-hand."""

from itertools import count
from typing import TYPE_CHECKING

import httpx2
import pytest

from skat.engine.declaration import SKAT_SIZE
from skat.web.auction import TABLE_AUCTION_BID_SUFFIX, TABLE_AUCTION_PASS_SUFFIX
from skat.web.declaring import (
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
)
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.playing import TABLE_CARD_SUFFIX
from skat.web.tables import TABLES_PATH
from tests.support.pods import FETCH, SAME_ORIGIN, new_command_id

if TYPE_CHECKING:
    from tests.support.pods import Pods
    from tests.support.skat_process import SkatProcess

pytestmark = [pytest.mark.postgres, pytest.mark.redis]

SEATS = 3
TRICKS = 10
TRICKS_BEFORE_THE_STOP = 4


class Hand:
    """The running hand of one table, each step taken at the next process that serves."""

    def __init__(self, pods: Pods) -> None:
        self.pods = pods
        self.table_id, self.cookies = pods.three_seated()
        self.serving = [pods.first, pods.second]
        self._turns = count()

    def process(self) -> SkatProcess:
        return self.serving[next(self._turns) % len(self.serving)]

    def view(self, seat: int = 1) -> dict:
        return self.pods.table_at(self.process(), self.table_id, self.cookies[seat - 1])

    def step(self, seat: int, suffix: str, **body: object) -> None:
        version = self.view(seat)["version"]
        answer = self.process().request(
            "POST",
            f"{TABLES_PATH}/{self.table_id}{suffix}",
            cookie=self.cookies[seat - 1],
            json={"command_id": new_command_id(), "version": version, **body},
            **SAME_ORIGIN,
        )
        assert answer.status_code == httpx2.codes.OK, answer.text

    def auction(self) -> int:
        """The first turn bids the lowest value and the others pass: the declarer's seat."""
        self.step(self.view()["hand"]["auction"]["turn_seat"], TABLE_AUCTION_BID_SUFFIX, value=18)
        while (turn := self.view()["hand"]["auction"]["turn_seat"]) is not None:
            self.step(turn, TABLE_AUCTION_PASS_SUFFIX)
        return self.view()["hand"]["declaring"]["declarer_seat"]

    def declare(self, declarer: int) -> None:
        self.step(declarer, TABLE_DECLARING_TAKE_SUFFIX)
        put_back = self.view(declarer)["hand"]["own_cards"][:SKAT_SIZE]
        self.step(declarer, TABLE_DECLARING_PUT_BACK_SUFFIX, cards=put_back)
        self.step(declarer, TABLE_DECLARING_DECLARE_SUFFIX, game="grand", hand=False, ouvert=False, announcement="none")

    def play_tricks(self, tricks: int) -> None:
        for _ in range(tricks * SEATS):
            turn = self.view()["hand"]["playing"]["turn_seat"]
            self.step(turn, TABLE_CARD_SUFFIX, **self.view(turn)["hand"]["playing"]["legal_cards"][0])

    def series_list_at(self, process: SkatProcess) -> list[dict]:
        path = f"{TABLES_PATH}/{self.table_id}{TABLE_LIST_SUFFIX}"
        return process.request("GET", path, cookie=self.cookies[0], **FETCH).json()["entries"]


def test_a_hand_is_played_through_a_stop_of_one_process_and_both_answer_the_same_series_list(fresh_pods):
    hand = Hand(fresh_pods)
    hand.declare(hand.auction())
    hand.play_tricks(TRICKS_BEFORE_THE_STOP)

    fresh_pods.first.stop()
    hand.serving = [fresh_pods.second]
    hand.play_tricks(1)
    fresh_pods.first.start()
    hand.serving = [fresh_pods.first, fresh_pods.second]
    hand.play_tricks(TRICKS - TRICKS_BEFORE_THE_STOP - 1)

    listed = hand.series_list_at(fresh_pods.first)
    assert len(listed) == 1
    assert hand.series_list_at(fresh_pods.second) == listed
