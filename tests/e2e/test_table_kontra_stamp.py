from typing import TYPE_CHECKING

import pytest
from playwright.sync_api import expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import button_of, reload_and_wait
from tests.e2e.support.kontra import (
    ContestedTable,
    kontra_sayer,
    plaque_line,
    says_kontra,
    stamp,
    stamps_after_the_moment,
)
from tests.e2e.support.people import PHONE

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.hands import PlayingTable

pytestmark = pytest.mark.e2e

KONTRA = text(SOURCE_LANGUAGE, "kontra.kontra")


def test_a_reload_after_a_word_shows_the_plaque_and_no_second_stamp(
    deal_a_game: Callable[..., PlayingTable], page_errors: list[str]
) -> None:
    table = deal_a_game(PHONE, declaring=ContestedTable)
    button_of(says_kontra(table), KONTRA).click()
    expect(stamp(table.watcher, kontra_sayer(table), KONTRA)).to_be_visible()

    reload_and_wait(table.watcher)

    expect(plaque_line(table.watcher, KONTRA, 2)).to_be_visible()
    expect(stamp(table.watcher, kontra_sayer(table), KONTRA)).to_have_count(stamps_after_the_moment(table.watcher))
    assert page_errors == []
