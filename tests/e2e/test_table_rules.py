import json
import uuid
from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Locator, Page, expect

from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.call_frame import FRAME, in_the_greeting_call, table_url
from tests.e2e.support.looks import Family, Look, on_its_look
from tests.e2e.support.people import DESKTOP, PHONE, WIDTHS
from tests.e2e.support.raw_http import RawSession
from tests.e2e.support.result_card import loosely
from tests.e2e.support.table_menu import menu_button, menu_key
from tests.e2e.support.tables import chair_of, sit_through_the_api, watch

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import FrameLocator

    from tests.e2e.support.browser_coverage import BrowserCoverage
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

CHIPS = text(SOURCE_LANGUAGE, "rules.button")
TAP_TARGET = 44
CLOSE = text(SOURCE_LANGUAGE, "rules.close")
OFFICIAL = text(SOURCE_LANGUAGE, "rules.chipOfficial")

EVERY_GIVING_UP = {"partner_agrees": True, "any_time": True, "refusing_costs_schneider": True}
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


def rules_row_opener(person: Page) -> Locator:
    """The control the focus returns to once the sheet the menu's row opened is closed."""
    return on_its_look(person, Family.FRAME, {Look.TODAY: chips_of, Look.LAMPE: menu_key})(person)


def open_and_close_the_sheet_by_the_menus_row(person: Page | FrameLocator) -> None:
    menu_button(person, word("rules.title")).click()
    expect(sheet_of(person)).to_be_visible()
    expect(sheet_of(person).locator(".rrow b")).to_have_text(
        [word("rules.namePoints"), word("rules.nameKontra"), word("rules.nameBock")]
    )
    sheet_of(person).get_by_role("button", name=CLOSE).click()
    expect(sheet_of(person)).to_be_hidden()


def lampe_alone(look: Look) -> None:
    if look is Look.TODAY:
        pytest.skip("today's bar keeps its chips during a hand, and only the new look writes the rules on the felt")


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
def test_the_menus_rules_row_opens_the_sheet_and_the_focus_returns_to_its_opener(
    looks_at: Callable[..., Page], form_factor: dict[str, Any]
) -> None:
    person = looks_at(form_factor, KONTRA_AND_BOCK)

    open_and_close_the_sheet_by_the_menus_row(person)

    expect(rules_row_opener(person)).to_be_focused()


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_seated_person_reads_the_rules_from_the_moment_the_table_opens(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    e2e_server: RunningServer,
    form_factor: dict[str, Any],
) -> None:
    person = open_person(username="anna", **form_factor)
    watch(person, e2e_server, open_through_the_api(e2e_server, member_of(person), KONTRA_AND_BOCK, str(uuid.uuid4())))

    expect_the_chips(person, word("rules.chipPoints"), word("rules.chipKontra"), word("rules.chipBock"))
    chips_of(person).click()
    expect(sheet_of(person)).to_be_visible()


def test_the_line_stands_not_during_a_hand_and_the_menus_row_opens_the_sheet(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    e2e_server: RunningServer,
    look: Look,
) -> None:
    lampe_alone(look)
    person = open_person(username="anna", **PHONE)
    path = open_through_the_api(e2e_server, member_of(person), KONTRA_AND_BOCK, str(uuid.uuid4()))
    watch(person, e2e_server, path)
    expect(chips_of(person)).to_be_visible()

    for seat, username in ((2, "ben"), (3, "cleo")):
        sit_through_the_api(open_person(username=username), e2e_server, path, seat)

    expect(chips_of(person)).to_have_count(0)
    open_and_close_the_sheet_by_the_menus_row(person)


def test_the_line_stands_not_in_a_calls_frame_and_the_menus_row_opens_the_sheet(
    open_person: Callable[..., Page],
    member_of: Callable[[Page], SignedInMember],
    browser_coverage: BrowserCoverage,
    framing_server: RunningServer,
    look: Look,
) -> None:
    lampe_alone(look)
    opener = open_person(username="anna", server=framing_server)
    path = open_through_the_api(framing_server, member_of(opener), KONTRA_AND_BOCK, str(uuid.uuid4()))
    visitor = open_person(username="dora", server=framing_server, **PHONE)

    with in_the_greeting_call(visitor, browser_coverage, framing_server, table_url(framing_server, path), greets=True):
        framed = visitor.frame_locator(FRAME)
        expect(framed.get_by_text(word("table.waitingForPlayers"), exact=True)).to_be_visible()
        expect(framed.get_by_role("button", name=CHIPS)).to_have_count(0)
        open_and_close_the_sheet_by_the_menus_row(framed)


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


def box_of(located: Locator) -> tuple[float, float, float, float]:
    box = located.bounding_box()
    assert box is not None
    return box["x"], box["y"], box["x"] + box["width"], box["y"] + box["height"]


def overlap(first: Locator, second: Locator) -> bool:
    left, top, right, bottom = box_of(first)
    other_left, other_top, other_right, other_bottom = box_of(second)
    return left < other_right and other_left < right and top < other_bottom and other_top < bottom


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_line_covers_no_plate_and_no_key_of_a_free_chair_with_every_rule_on(
    looks_at: Callable[..., Page], look: Look, form_factor: dict[str, Any]
) -> None:
    lampe_alone(look)
    person = looks_at(form_factor, {"show_running_points": True, **EVERY_RULE, "give_up": EVERY_GIVING_UP})
    line = chips_of(person)

    expect_the_chips(
        person,
        *(word(f"rules.chip{rule}") for rule in ("Points", "Kontra", "Ramsch", "Bock", "Refusal", "GiveUp")),
    )
    assert box_of(line)[3] - box_of(line)[1] >= TAP_TARGET
    chairs = [chair_of(person, seat) for seat in (1, 2, 3)]
    # The new look's plate only groups its words; the card around it is what a person sees as the plate.
    plates = [chair.locator(".card") for chair in chairs]
    keys = [key for chair in chairs for key in chair.get_by_role("button").all()]
    assert keys
    for covered in (*plates, *keys):
        assert not overlap(line, covered), covered
