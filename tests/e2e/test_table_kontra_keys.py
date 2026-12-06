from typing import TYPE_CHECKING, ClassVar

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of
from tests.e2e.support.hands import deal_playing_table
from tests.e2e.support.kontra import KONTRA_OPTIONS, ContestedTable
from tests.e2e.support.people import PHONE

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

KONTRA = text(SOURCE_LANGUAGE, "kontra.kontra")


class AnyOpponentTable(ContestedTable):
    """The rearhand, who did not bid, may say Kontra as well."""

    options: ClassVar[Mapping[str, object]] = {"kontra": KONTRA_OPTIONS}


def test_where_any_opponent_may_say_kontra_the_one_who_did_not_bid_has_the_key(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    table = deal_playing_table(open_person, e2e_server, member_of, page_errors, PHONE, declaring=AnyOpponentTable)

    expect(button_of(table.pages[table.seat_at["rearhand"]], KONTRA)).to_be_visible()
    assert page_errors == []
