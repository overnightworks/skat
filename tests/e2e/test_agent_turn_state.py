"""What an agent's runner states about its turns shows at its chair for every viewer: its eyes while its model works on
a turn, and under its name why its turns do not answer.
"""

import itertools
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import pytest
from agents.turn import StopOutcome
from playwright.sync_api import Page, expect

from skat.table.turn_state import THINKING_CAP_SECONDS
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.lampe import agent_row_turn_state, stopped_line, thinking_eyes
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.lobby import open_card, own_entry
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.table_menu import open_agents_panel
from tests.e2e.support.tables import (
    call_through_the_api,
    chair_of,
    open_new_table,
    open_start_page,
    sit_in,
    table_answer,
    table_id_of,
    watch,
)
from tests.support.sign_in_settings import A_CALLERS_GROUP

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from agents.member import Standing
    from playwright.sync_api import Locator

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

AGENT_NAME = "Nova"
SAYS_IT_THINKS = re.compile(re.escape(text(SOURCE_LANGUAGE, "table.thinks")))
BUDGET_SPENT = kit_text("turnState.budgetSpent")
INVITATION_WITHIN_SECONDS = 15
# Whether the line reaches past the box it stands in, so that its words are cut.
WORDS_REACH_PAST_THEIR_PLATE = "box => box.scrollWidth > box.clientWidth"
# The chair the third person takes; the owner sits on the first and the agent takes the one left.
THIRD_PERSONS_SEAT = 2
MILLISECONDS_PER_SECOND = 1000
# An owner keeps the agents of every test that signed in as them, and an agent the chair it took, so each test has an
# owner and an agent of its own.
owner_numbers = itertools.count(1)


@dataclass(frozen=True)
class SeatedAgent:
    """An agent on a chair of the table its owner opened, in a hand that runs, with the owner's page and a watcher's."""

    owner: Page
    watcher: Page
    agent: ListeningAgent
    place: Standing
    seat: int
    owner_name: str

    @property
    def viewers(self) -> tuple[Page, Page]:
        return (self.owner, self.watcher)

    def state(self, *, thinking: bool = False, stopped: StopOutcome | None = None) -> None:
        self.agent.state_turn(self.place, thinking=thinking, stopped=stopped)


@pytest.fixture
def seated(
    request: pytest.FixtureRequest,
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    realm_reusing_refresh_tokens: None,
) -> Iterator[SeatedAgent]:
    """The agent called to the table and seated as its third sitter, so every chair holds the cards of a hand, on pages
    of the form a test names, a desktop's when it names none.
    """
    form = getattr(request, "param", DESKTOP)
    number = next(owner_numbers)
    owner_name = f"owner-of-nova-{number}"
    owner = record_page_errors(open_person(username=owner_name, groups=(A_CALLERS_GROUP,), **form), page_errors)
    path = open_new_table(owner, e2e_server)
    third = record_page_errors(open_person(username="ben", **form), page_errors)
    watch(third, e2e_server, path)
    sit_in(third, THIRD_PERSONS_SEAT)
    watcher = record_page_errors(open_person(username="dora", **form), page_errors)
    watch(watcher, e2e_server, path)
    subject = f"agent-subject-nova-states-its-turns-{number}"
    agent = ListeningAgent(e2e_server, member_of(owner).account.id, AGENT_NAME, subject)
    try:
        call_through_the_api(owner, e2e_server, path, AGENT_NAME, INVITATION_WITHIN_SECONDS)
        place = agent.invitation_within(owner, INVITATION_WITHIN_SECONDS)
        agent.accept(place)
        chairs = table_answer(owner, e2e_server, table_id_of(path))["chairs"]
        seat = next(chair["seat"] for chair in chairs if chair["occupant_name"] == AGENT_NAME)
        yield SeatedAgent(owner, watcher, agent, place, seat, owner_name)
    finally:
        agent.close()


@pytest.mark.parametrize("seated", WIDTHS, indirect=True)
def test_what_an_agent_states_about_its_turns_shows_at_its_chair_for_every_viewer_until_its_next_statement(
    seated: SeatedAgent, page_errors: list[str]
) -> None:
    seated.state(thinking=True)

    for person in seated.viewers:
        expect(thinking_eyes(person, seated.seat)).to_be_visible()
        expect(chair_of(person, seated.seat)).to_have_accessible_name(SAYS_IT_THINKS)
        expect(stopped_line(person, seated.seat)).to_have_count(0)

    seated.state(stopped=StopOutcome.BUDGET_SPENT)

    for person in seated.viewers:
        expect(stopped_line(person, seated.seat)).to_be_visible()
        expect(stopped_line(person, seated.seat)).to_have_text(BUDGET_SPENT)
        assert not stopped_line(person, seated.seat).evaluate(WORDS_REACH_PAST_THEIR_PLATE)
        expect(thinking_eyes(person, seated.seat)).to_have_count(0)
        expect(chair_of(person, seated.seat)).not_to_have_accessible_name(SAYS_IT_THINKS)

    seated.state()

    for person in seated.viewers:
        expect(stopped_line(person, seated.seat)).to_have_count(0)
        expect(thinking_eyes(person, seated.seat)).to_have_count(0)
    assert page_errors == []


def test_the_mark_of_thinking_ends_on_a_page_once_its_clock_has_counted_the_seconds_the_answer_brought(
    seated: SeatedAgent,
) -> None:
    seated.watcher.clock.install()
    seated.state(thinking=True)
    for person in seated.viewers:
        expect(thinking_eyes(person, seated.seat)).to_have_count(1)

    seated.watcher.clock.fast_forward(THINKING_CAP_SECONDS * MILLISECONDS_PER_SECOND)

    expect(thinking_eyes(seated.watcher, seated.seat)).to_have_count(0)
    expect(chair_of(seated.watcher, seated.seat)).not_to_have_accessible_name(SAYS_IT_THINKS)
    expect(thinking_eyes(seated.owner, seated.seat)).to_have_count(1)


@pytest.mark.parametrize("seated", WIDTHS, indirect=True)
def test_the_agents_panels_here_row_shows_the_outcome_its_agent_stated_until_it_answers_again(
    seated: SeatedAgent, page_errors: list[str]
) -> None:
    open_agents_panel(seated.owner)
    expect(agent_row_turn_state(seated.owner, AGENT_NAME)).to_have_count(0)

    seated.state(stopped=StopOutcome.BUDGET_SPENT)

    expect(agent_row_turn_state(seated.owner, AGENT_NAME)).to_have_text(BUDGET_SPENT)
    assert not agent_row_turn_state(seated.owner, AGENT_NAME).evaluate(WORDS_REACH_PAST_THEIR_PLATE)

    seated.state()

    expect(agent_row_turn_state(seated.owner, AGENT_NAME)).to_have_count(0)
    assert page_errors == []


def agents_entry(person: Page, seated: SeatedAgent, *, sitting: bool) -> Locator:
    """The table's entry on the start page: the owner's own, the watcher's open one."""
    return own_entry(person, seated.owner_name) if sitting else open_card(person, seated.owner_name)


def agents_lobby_line(entry: Locator) -> Locator:
    """The line under the agent's name on its plate in the entry."""
    return entry.locator(".lobby-seat").filter(has_text=AGENT_NAME).locator(".lobby-stopped")


def expect_the_plates_to_hold_their_words_and_leave_each_other_alone(entry: Locator) -> None:
    assert not entry.locator(".lobby-stopped").evaluate_all(f"lines => lines.some({WORDS_REACH_PAST_THEIR_PLATE})")
    edges = entry.locator(".lobby-plate").evaluate_all(
        "plates => plates.map(plate => plate.getBoundingClientRect()).map(({left, right}) => [left, right])"
    )
    edges.sort()
    assert all(before[1] <= after[0] for before, after in itertools.pairwise(edges))


@pytest.mark.parametrize("seated", WIDTHS, indirect=True)
def test_the_lobby_shows_the_outcome_an_agent_stated_under_its_name_at_its_seat_for_every_viewer_until_it_answers_again(
    seated: SeatedAgent, e2e_server: RunningServer, page_errors: list[str]
) -> None:
    sitters = ((seated.owner, True), (seated.watcher, False))
    for person, _ in sitters:
        open_start_page(person, e2e_server)
    for person, sitting in sitters:
        expect(agents_entry(person, seated, sitting=sitting)).to_be_visible()
        expect(agents_lobby_line(agents_entry(person, seated, sitting=sitting))).to_have_count(0)

    seated.state(stopped=StopOutcome.BUDGET_SPENT)

    for person, sitting in sitters:
        entry = agents_entry(person, seated, sitting=sitting)
        expect(agents_lobby_line(entry)).to_have_text(BUDGET_SPENT)
        expect_the_plates_to_hold_their_words_and_leave_each_other_alone(entry)

    seated.state()

    for person, sitting in sitters:
        expect(agents_lobby_line(agents_entry(person, seated, sitting=sitting))).to_have_count(0)
    assert page_errors == []
