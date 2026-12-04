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
from skat.web.calling import AGENT_ADDERS_GROUP
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.lampe import stopped_line, thinking_eyes
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.tables import call_through_the_api, chair_of, open_new_table, sit_in, table_id_of, watch
from tests.e2e.support.turn_key import let_it_move

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from agents.member import Standing

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember

pytestmark = pytest.mark.e2e

AGENT_NAME = "Nova"
SAYS_IT_THINKS = re.compile(re.escape(text(SOURCE_LANGUAGE, "table.thinks")))
BUDGET_SPENT = kit_text("turnState.budgetSpent")
INVITATION_WITHIN_SECONDS = 15
# The chair the third person takes; the owner sits on the first and the agent takes the one left.
THIRD_PERSONS_SEAT = 2
MILLISECONDS_PER_SECOND = 1000
# Whether the eyes play a movement that never ends by itself.
WANDERING = "(eyes) => eyes.getAnimations().some((played) => played.effect.getComputedTiming().iterations === Infinity)"
# Whether the eyes stand off the middle of the face.
ASIDE = "(eyes) => new DOMMatrixReadOnly(getComputedStyle(eyes).transform).m41 !== 0"
# Whether everything the line holds lies inside it.
HOLDS_ITS_WORDS = "(line) => line.scrollWidth <= line.clientWidth"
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
    member_of: Callable[[Page], SeededMember],
    page_errors: list[str],
    realm_reusing_refresh_tokens: None,
) -> Iterator[SeatedAgent]:
    """The agent called to the table and seated as its third sitter, so every chair holds the cards of a hand, on pages
    of the form a test names, a desktop's when it names none.
    """
    form = getattr(request, "param", DESKTOP)
    number = next(owner_numbers)
    owner = record_page_errors(
        open_person(username=f"owner-of-nova-{number}", groups=(AGENT_ADDERS_GROUP,), **form), page_errors
    )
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
        chairs = owner.request.get(f"{e2e_server.base_url}{TABLES_PATH}/{table_id_of(path)}").json()["chairs"]
        seat = next(chair["seat"] for chair in chairs if chair["occupant_name"] == AGENT_NAME)
        yield SeatedAgent(owner, watcher, agent, place, seat)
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


def test_a_thinking_agents_eyes_wander_on_a_page_that_moves_and_stand_aside_on_one_that_does_not(
    seated: SeatedAgent,
) -> None:
    moving = let_it_move(seated.watcher)

    seated.state(thinking=True)

    wandering = thinking_eyes(moving, seated.seat)
    still = thinking_eyes(seated.owner, seated.seat)
    expect(wandering).to_have_count(1)
    expect(still).to_have_count(1)
    assert wandering.evaluate(WANDERING)
    assert not still.evaluate(WANDERING)
    assert still.evaluate(ASIDE)


@pytest.mark.parametrize("seated", WIDTHS, indirect=True)
def test_every_reason_an_agents_turns_stop_stands_under_its_name_without_reaching_past_its_plate(
    seated: SeatedAgent,
) -> None:
    shown = dict.fromkeys(seated.viewers, "")

    for outcome in StopOutcome:
        seated.state(stopped=outcome)

        for person in seated.viewers:
            line = stopped_line(person, seated.seat)
            expect(line).not_to_have_text(shown[person])
            shown[person] = line.inner_text()
            assert line.evaluate(HOLDS_ITS_WORDS), f"{outcome} reaches past the plate"
