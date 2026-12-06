import json
import uuid
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.result_card import loosely
from tests.e2e.support.table_menu import menu_button
from tests.e2e.support.tables import watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

CHIPS = text(SOURCE_LANGUAGE, "rules.button")
CLOSE = text(SOURCE_LANGUAGE, "rules.close")
OFFICIAL = text(SOURCE_LANGUAGE, "rules.chipOfficial")

RUNNING_POINTS_ONLY = {"show_running_points": True}
KONTRA_AND_BOCK = {
    "show_running_points": True,
    "kontra": {"sayer": "bidders-only", "reach": "up-to-hirsch", "deadline": "own-card"},
    "bock": {"triggers": ["sixty-sixty", "schneider", "schwarz"], "overlap": "append"},
}
EVERY_RULE = {
    "kontra": {"sayer": "bidders-only", "reach": "up-to-hirsch", "deadline": "own-card"},
    "ramsch": {
        "occasion": "passed-in",
        "scoring": "points",
        "jungfrau": "doubles-loser",
        "durchmarsch": "wins-120",
        "pushing": {"rule": "jacks-stay"},
    },
    "bock": {
        "triggers": [
            "total-ending-in-00",
            "schwarz",
            "schneider",
            "passed-in",
            "re",
            "lost-after-kontra",
            "won-grand-hand",
            "sixty-sixty",
        ],
        "overlap": "append",
    },
}


def word(key: Any, **gaps: str) -> str:
    return text(SOURCE_LANGUAGE, key, **gaps)


def open_through_the_api(
    server: RunningServer, opener: SignedInMember, options: dict[str, object] | None, command_id: str
) -> str:
    """The path of a table an agent or a script opened with these options."""
    body: dict[str, object] = {"command_id": command_id, "series_length": 30}
    if options is not None:
        body["options"] = options
    answer = json.loads(RawSession(server, opener).post(TABLES_PATH, body))
    return f"/t/{answer['id']}"


@pytest.fixture
def looks_at(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    e2e_server: RunningServer,
    page_errors: list[str],
) -> Callable[[dict[str, Any], dict[str, object] | None], Page]:
    """A signed-in person who looks at a table a member opened through the API with these options."""

    def look(form_factor: dict[str, Any], options: dict[str, object] | None) -> Page:
        opener = open_person(username="anna", **DESKTOP)
        path = open_through_the_api(e2e_server, member_of(opener), options, str(uuid.uuid4()))
        person = record_page_errors(open_person(username="dora", **form_factor), page_errors)
        watch(person, e2e_server, path)
        return person

    return look


def chips_of(person: Page) -> Locator:
    return person.get_by_role("button", name=CHIPS)


def expect_the_chips(person: Page, *chips: str) -> None:
    """The button of the rules reads these chips, in this order, and nothing else."""
    expect(chips_of(person)).to_have_text(loosely(*chips))


def sheet_of(person: Page) -> Locator:
    return person.get_by_role("dialog", name=word("rules.title"), exact=True)


@pytest.mark.parametrize("form_factor", WIDTHS)
@pytest.mark.parametrize(
    ("options", "chips"),
    [
        (KONTRA_AND_BOCK, ("rules.chipPoints", "rules.chipKontra", "rules.chipBock")),
        (
            {"show_running_points": True, **EVERY_RULE},
            ("rules.chipPoints", "rules.chipKontra", "rules.chipRamsch", "rules.chipBock"),
        ),
    ],
    ids=["kontra-and-bock", "every-rule"],
)
def test_a_watcher_sees_the_chips_of_a_table_opened_with_options(
    looks_at: Callable[..., Page], form_factor: dict[str, Any], options: dict[str, object], chips: tuple[str, ...]
) -> None:
    person = looks_at(form_factor, options)

    expect_the_chips(person, *(word(chip) for chip in chips))


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_both_special_rules_of_giving_up_show_one_chip_and_a_row_each(
    looks_at: Callable[..., Page], form_factor: dict[str, Any]
) -> None:
    person = looks_at(form_factor, {"give_up": {"partner_agrees": True, "any_time": True}})

    expect_the_chips(person, word("rules.chipGiveUp"))
    chips_of(person).click()
    expect(sheet_of(person).locator(".rrow b")).to_have_text(
        [word("rules.nameGiveUpPartner"), word("rules.nameGiveUpAnyTime")]
    )
    expect(sheet_of(person).locator(".rrow small span")).to_have_text(
        [word("rules.giveUpPartnerAgrees"), word("rules.giveUpAnyTime")]
    )


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_table_without_options_shows_the_chip_official_and_its_sheet_names_the_official_rules(
    looks_at: Callable[..., Page], form_factor: dict[str, Any]
) -> None:
    person = looks_at(form_factor, None)

    expect_the_chips(person, OFFICIAL)
    chips_of(person).click()
    expect(sheet_of(person)).to_be_visible()
    expect(sheet_of(person).get_by_text(word("rules.lockBadge"))).to_be_visible()
    expect(sheet_of(person).locator(".rrow b")).to_have_text([word("rules.nameOfficial")])
    expect(sheet_of(person).locator(".rrow small span")).to_have_text([word("rules.officialUnchanged")])


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_sheet_lists_a_row_per_rule_and_closes_by_its_button_and_by_escape_with_the_focus_back_on_the_chips(
    looks_at: Callable[..., Page], form_factor: dict[str, Any]
) -> None:
    person = looks_at(form_factor, KONTRA_AND_BOCK)
    sheet = sheet_of(person)

    chips_of(person).click()

    expect(sheet).to_be_visible()
    expect(sheet.locator(".rrow b")).to_have_text(
        [word("rules.namePoints"), word("rules.nameKontra"), word("rules.nameBock")]
    )
    expect(sheet.locator(".rrow").nth(1).locator("small span")).to_have_text(
        [
            word("rules.kontraSayerBiddersOnly"),
            word("rules.kontraReachUpToHirsch"),
            word("rules.kontraDeadlineOwnCard"),
        ]
    )
    expect(sheet.get_by_role("button", name=word("rules.info"))).to_be_visible()
    sheet.get_by_role("button", name=word("rules.info")).click()
    expect(sheet.get_by_text(word("rules.lockInfo"))).to_be_visible()
    sheet.get_by_role("button", name=CLOSE).click()
    expect(sheet).to_be_hidden()
    expect(chips_of(person)).to_be_focused()
    chips_of(person).click()
    expect(sheet).to_be_visible()
    person.keyboard.press("Escape")
    expect(sheet).to_be_hidden()
    expect(chips_of(person)).to_be_focused()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_menus_rules_row_opens_the_sheet_and_the_focus_returns_to_the_chips(
    looks_at: Callable[..., Page], form_factor: dict[str, Any]
) -> None:
    person = looks_at(form_factor, KONTRA_AND_BOCK)

    menu_button(person, word("rules.title")).click()

    expect(sheet_of(person)).to_be_visible()
    expect(sheet_of(person).locator(".rrow b")).to_have_text(
        [word("rules.namePoints"), word("rules.nameKontra"), word("rules.nameBock")]
    )
    sheet_of(person).get_by_role("button", name=CLOSE).click()
    expect(sheet_of(person)).to_be_hidden()
    expect(chips_of(person)).to_be_focused()


def test_the_chips_are_reached_by_tab_and_opened_by_enter(looks_at: Callable[..., Page]) -> None:
    person = looks_at(DESKTOP, RUNNING_POINTS_ONLY)

    for _ in range(5):
        person.keyboard.press("Tab")
        if chips_of(person).evaluate("chips => chips === document.activeElement"):
            break
    person.keyboard.press("Enter")

    expect(sheet_of(person)).to_be_visible()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_table_opened_with_every_rule_reads_all_its_rows(
    looks_at: Callable[..., Page], form_factor: dict[str, Any]
) -> None:
    person = looks_at(form_factor, EVERY_RULE)
    sheet = sheet_of(person)

    chips_of(person).click()

    expect(sheet.locator(".rrow b")).to_have_text(
        [word("rules.nameKontra"), word("rules.nameRamsch"), word("rules.namePushing"), word("rules.nameBock")]
    )
    expect(sheet.locator(".rrow").nth(1).locator("small span")).to_have_text(
        [
            word("rules.ramschScoringPoints"),
            word("rules.jungfrauDoublesLoser"),
            word("rules.durchmarschWins120"),
        ]
    )
    expect(sheet.locator(".rrow").nth(2).locator("small span")).to_have_text([word("rules.pushingJacksStay")])
    bock = sheet.locator(".rrow").nth(3).locator("small span")
    expect(bock).to_have_count(2)
    expect(bock.nth(1)).to_have_text(word("rules.bockOverlapAppend"))
    trigger_words = [
        word(f"rules.bockTrigger{trigger}")
        for trigger in (
            "SixtySixty",
            "WonGrandHand",
            "LostAfterKontra",
            "Re",
            "PassedIn",
            "Schneider",
            "Schwarz",
            "TotalEndingIn00",
        )
    ]
    expect(bock.nth(0)).to_have_text(
        word("rules.bockTriggers", triggers=f"{', '.join(trigger_words[:-1])} und {trigger_words[-1]}")
    )
