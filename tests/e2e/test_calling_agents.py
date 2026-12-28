"""A person with the right to an owner's agents opens the table's menu, taps „Rufen“ on an agent's row and the agent
sits, or taps „Bitten zu gehen“ on the row of a seated agent and the chair opens.
"""

from http import HTTPMethod
from typing import TYPE_CHECKING

import pytest
from agents.calling import callers_group
from playwright.sync_api import expect

from skat.web.calling import TABLE_AGENT_CALL_SUFFIX, TABLE_AGENT_SEND_AWAY_SUFFIX, TABLE_AGENTS_SUFFIX
from skat.web.tables import TABLES_PATH
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.browser import record_page_errors, request_from_server, subject_of
from tests.e2e.support.call_frame import call_label, sits_note
from tests.e2e.support.early_end import seat_notice
from tests.e2e.support.kit_words import kit_text
from tests.e2e.support.listening_agent import ListeningAgent
from tests.e2e.support.people import DESKTOP, WIDTHS
from tests.e2e.support.server import server_of_its_own
from tests.e2e.support.table_menu import (
    AGENTS,
    MENU,
    agents_panel,
    close_table_menu,
    menu_button,
    open_agents_panel,
    open_table_menu,
)
from tests.e2e.support.tables import (
    agent_mark_of,
    expect_a_hand_dealt,
    open_new_table,
    plate_of,
    sit_in,
    table_id_of,
    watch,
)
from tests.support.sign_in_settings import A_CALLERS_GROUP

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import Page, Route

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

CALLING = kit_text("agent.calling")
BUSY = kit_text("agent.busy")
EMPTY = kit_text("agent.empty")
LIST_FAILED = text(SOURCE_LANGUAGE, "table.seriesListFailed")
SERVICE_UNAVAILABLE = 503
SEAT_FREE = text(SOURCE_LANGUAGE, "table.seatFree")
# A point of the page outside the menu.
BESIDE_THE_LIST = (4, 4)
INVITATION_WITHIN_SECONDS = 15
# The kit shows an outcome for a few seconds, after which a row whose agent may not be called again leaves the list.
OUTCOME_LAPSES_MS = 15_000
# The page's fetches leave this long after the call, so they leave while the test already waits for the agent.
DELAY_FETCHES = """
    const send = window.fetch;
    window.fetch = (...request) => new Promise((resolve) => setTimeout(resolve, 300)).then(() => send(...request));
"""


def ask_to_leave_label(name: str) -> str:
    return kit_text("agent.askToLeaveLabel", name=name)


@pytest.fixture
def caller(open_person: Callable[..., Page], realm_reusing_refresh_tokens: None, page_errors: list[str]) -> Page:
    return record_page_errors(open_person(username="felix", groups=(A_CALLERS_GROUP,), **DESKTOP), page_errors)


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_a_failed_read_of_the_agents_leaves_the_panel_without_a_call_key_until_a_read_succeeds(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    # The browser logs the refused read as a console error; that failure is the point of this test.
    felix = record_page_errors(
        open_person(username="felix-reads", groups=(A_CALLERS_GROUP,), **DESKTOP), page_errors, console=False
    )
    open_new_table(felix, e2e_server)
    agent = ListeningAgent(e2e_server, member_of(felix).account.id, "Raphael", "agent-subject-raphael")

    def fail(route: Route) -> None:
        route.fulfill(status=SERVICE_UNAVAILABLE, content_type="application/json", body="{}")

    try:
        open_agents_panel(felix)
        expect(felix.get_by_role("button", name=call_label("Raphael"))).to_be_visible()
        felix.keyboard.press("Escape")
        felix.route(f"**{TABLE_AGENTS_SUFFIX}", fail)

        panel = open_agents_panel(felix)

        expect(panel.get_by_role("alert")).to_have_text(LIST_FAILED)
        expect(felix.get_by_role("button", name=call_label("Raphael"))).to_have_count(0)
        felix.unroute(f"**{TABLE_AGENTS_SUFFIX}")
        felix.keyboard.press("Escape")
        open_agents_panel(felix)
        expect(felix.get_by_role("button", name=call_label("Raphael"))).to_be_visible()
    finally:
        agent.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_owner_calls_a_listening_agent_and_every_page_sees_it_sit(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict,
) -> None:
    felix = record_page_errors(
        open_person(username="felix-calls", groups=(A_CALLERS_GROUP,), **form_factor), page_errors
    )
    path = open_new_table(felix, e2e_server)
    anna = record_page_errors(open_person(username="anna-watches", **DESKTOP), page_errors)
    watch(anna, e2e_server, path)
    agent = ListeningAgent(e2e_server, member_of(felix).account.id, "Leonardo", "agent-subject-leonardo")
    try:
        open_agents_panel(felix)
        felix.get_by_role("button", name=call_label("Leonardo")).click()
        expect(felix.get_by_text(CALLING)).to_be_visible()
        agent.accept(agent.invitation_within(felix, INVITATION_WITHIN_SECONDS))
        for person in (felix, anna):
            expect(plate_of(person, 2)).to_contain_text("Leonardo")
            expect(agent_mark_of(person, 2)).to_be_visible()
        expect(seat_notice(felix).get_by_text(sits_note("Leonardo"))).to_be_visible()
        expect(menu_button(anna, AGENTS)).to_have_count(0)
    finally:
        agent.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_owner_sends_a_seated_agent_away_mid_hand_and_the_row_offers_the_call_again(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict,
) -> None:
    felix = record_page_errors(
        open_person(username="felix-sends-away", groups=(A_CALLERS_GROUP,), **form_factor), page_errors
    )
    path = open_new_table(felix, e2e_server)
    ben = record_page_errors(open_person(username="ben-keeps-his-chair", **DESKTOP), page_errors)
    watch(ben, e2e_server, path)
    sit_in(ben, 2)
    agent = ListeningAgent(e2e_server, member_of(felix).account.id, "Nova", "agent-subject-nova-leaves")
    try:
        open_agents_panel(felix)
        felix.get_by_role("button", name=call_label("Nova")).click()
        agent.accept(agent.invitation_within(felix, INVITATION_WITHIN_SECONDS))
        expect(plate_of(felix, 3)).to_contain_text("Nova")
        expect_a_hand_dealt(felix)

        felix.get_by_role("button", name=ask_to_leave_label("Nova")).click()

        for person in (felix, ben):
            expect(plate_of(person, 3)).to_contain_text(SEAT_FREE)
            expect(plate_of(person, 3)).not_to_contain_text("Nova")
        expect(felix.get_by_role("button", name=call_label("Nova"))).to_be_visible()
    finally:
        agent.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_owner_whose_groups_cannot_be_read_sends_his_own_agent_away_from_the_page(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict,
) -> None:
    olgas_group = callers_group(subject_of("olga-owns-nova"))
    felix = record_page_errors(
        open_person(username="felix-calls-for-olga", groups=(olgas_group,), **DESKTOP), page_errors
    )
    path = open_new_table(felix, e2e_server)
    olga = record_page_errors(open_person(username="olga-owns-nova", **form_factor), page_errors)
    watch(olga, e2e_server, path)
    agent = ListeningAgent(e2e_server, member_of(olga).account.id, "Nova", "agent-subject-nova-of-olga")
    try:
        open_agents_panel(felix)
        felix.get_by_role("button", name=call_label("Nova")).click()
        agent.accept(agent.invitation_within(felix, INVITATION_WITHIN_SECONDS))
        expect(plate_of(olga, 2)).to_contain_text("Nova")

        open_agents_panel(olga)
        olga.get_by_role("button", name=ask_to_leave_label("Nova")).click()

        for person in (felix, olga):
            expect(plate_of(person, 2)).to_contain_text(SEAT_FREE)
            expect(plate_of(person, 2)).not_to_contain_text("Nova")
    finally:
        agent.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_two_owners_in_no_group_each_list_call_and_send_away_only_their_own_agent(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    felix = record_page_errors(open_person(username="felix-owns-mozart", groups=(), **DESKTOP), page_errors)
    path = open_new_table(felix, e2e_server)
    olga = record_page_errors(open_person(username="olga-owns-bach", groups=(), **DESKTOP), page_errors)
    watch(olga, e2e_server, path)
    agents_url = f"{e2e_server.base_url}{TABLES_PATH}/{table_id_of(path)}{TABLE_AGENTS_SUFFIX}"
    headers = {"Origin": e2e_server.base_url}
    owners = (felix, olga)
    names = ("Mozart", "Bach")
    agents = [
        ListeningAgent(e2e_server, member_of(owner).account.id, name, f"agent-subject-{name.lower()}-of-one-owner")
        for owner, name in zip(owners, names, strict=True)
    ]
    try:
        keys = []
        for owner, own, others in zip(owners, names, reversed(names), strict=True):
            open_agents_panel(owner)
            expect(owner.get_by_role("button", name=call_label(own))).to_be_visible()
            expect(owner.get_by_role("button", name=call_label(others))).to_have_count(0)
            (row,) = request_from_server(owner, agents_url).json()["rows"]
            keys.append(row["key"])
        for owner, others_key in zip(owners, reversed(keys), strict=True):
            call = f"{agents_url}/{others_key}{TABLE_AGENT_CALL_SUFFIX}"
            crafted = request_from_server(owner, call, method=HTTPMethod.POST, headers=headers)
            assert (crafted.status, crafted.json()) == (409, {"reason": "not-allowed"})

        for owner, name, agent, seat in zip(owners, names, agents, (2, 3), strict=True):
            owner.get_by_role("button", name=call_label(name)).click()
            agent.accept(agent.invitation_within(owner, INVITATION_WITHIN_SECONDS))
            expect(plate_of(owner, seat)).to_contain_text(name)

        for owner, own, others, others_key in zip(owners, names, reversed(names), reversed(keys), strict=True):
            expect(owner.get_by_role("button", name=ask_to_leave_label(own))).to_be_visible()
            expect(owner.get_by_role("button", name=ask_to_leave_label(others))).to_have_count(0)
            crafted = request_from_server(
                owner,
                f"{agents_url}/{others_key}{TABLE_AGENT_SEND_AWAY_SUFFIX}",
                method=HTTPMethod.POST,
                data={"command_id": f"crafted-send-away-of-{others}"},
                headers=headers,
            )
            assert (crafted.status, crafted.json()) == (409, {"reason": "not-allowed"})

        for owner, name, seat in zip(owners, names, (2, 3), strict=True):
            owner.get_by_role("button", name=ask_to_leave_label(name)).click()
            expect(plate_of(owner, seat)).to_contain_text(SEAT_FREE)
    finally:
        for agent in agents:
            agent.close()


def test_the_menu_names_the_agents_in_one_row_that_opens_their_list_in_a_panel_of_its_own(
    caller: Page,
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
) -> None:
    open_new_table(caller, e2e_server)
    agent = ListeningAgent(e2e_server, member_of(caller).account.id, "Donatello", "agent-subject-donatello")
    try:
        menu = open_table_menu(caller)
        expect(menu.get_by_role("button", name=call_label("Donatello"))).to_have_count(0)

        menu.get_by_role("button", name=AGENTS, exact=True).click()

        expect(caller.locator(MENU)).to_be_hidden()
        expect(agents_panel(caller).get_by_role("button", name=call_label("Donatello"))).to_be_visible()
    finally:
        agent.close()


def test_a_call_the_page_sends_while_the_test_waits_for_the_agent_still_reaches_the_server(
    caller: Page,
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
) -> None:
    open_new_table(caller, e2e_server)
    agent = ListeningAgent(e2e_server, member_of(caller).account.id, "Raphael", "agent-subject-raphael")
    try:
        open_agents_panel(caller)
        expect(caller.get_by_role("button", name=call_label("Raphael"))).to_be_visible()
        caller.evaluate(DELAY_FETCHES)
        caller.get_by_role("button", name=call_label("Raphael")).click()
        agent.accept(agent.invitation_within(caller, INVITATION_WITHIN_SECONDS))
        expect(plate_of(caller, 2)).to_contain_text("Raphael")
    finally:
        agent.close()


def test_two_agents_of_one_owner_are_called_one_after_the_other_and_both_sit(
    caller: Page,
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
) -> None:
    open_new_table(caller, e2e_server)
    owner = member_of(caller).account.id
    mozart = ListeningAgent(e2e_server, owner, "Mozart", "agent-subject-mozart")
    leonardo = ListeningAgent(e2e_server, owner, "Leonardo", "agent-subject-leonardo-two")
    try:
        for seat, name, agent in ((2, "Mozart", mozart), (3, "Leonardo", leonardo)):
            open_agents_panel(caller)
            caller.get_by_role("button", name=call_label(name)).click()
            invited = agent.invitation_within(caller, INVITATION_WITHIN_SECONDS)
            agent.accept(invited)
            expect(plate_of(caller, seat)).to_contain_text(name)
            expect(agent_mark_of(caller, seat)).to_be_visible()
            close_table_menu(caller)
        for agent in (mozart, leonardo):
            seated = next(standing for standing in agent.standings() if standing.place == invited.place)
            assert seated.serves_view
            agent.view(seated)
            assert [line.kind for line in agent.window(seated).entries] == ["deal"]
    finally:
        mozart.close()
        leonardo.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_busy_answer_shows_on_the_callers_row_alone_and_the_row_leaves_once_read_and_stays_away(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict,
) -> None:
    felix = record_page_errors(
        open_person(username="felix-hears-busy", groups=(A_CALLERS_GROUP,), **form_factor), page_errors
    )
    path = open_new_table(felix, e2e_server)
    guests = [
        record_page_errors(open_person(username=f"guest-{seat}-keeps-busy", **DESKTOP), page_errors) for seat in (2, 3)
    ]
    agent = ListeningAgent(e2e_server, member_of(felix).account.id, "Michelangelo", "agent-subject-michelangelo")
    try:
        panel = open_agents_panel(felix)
        felix.get_by_role("button", name=call_label("Michelangelo")).click()
        invitation = agent.invitation_within(felix, INVITATION_WITHIN_SECONDS)
        for seat, guest in zip((2, 3), guests, strict=True):
            watch(guest, e2e_server, path)
            sit_in(guest, seat)
            expect(plate_of(felix, seat)).not_to_contain_text(SEAT_FREE)

        agent.accept_refused(invitation)

        expect(felix.get_by_text(BUSY)).to_be_visible()
        expect(guests[0].get_by_text(BUSY)).to_have_count(0)
        expect(panel.get_by_text("Michelangelo")).to_have_count(0, timeout=OUTCOME_LAPSES_MS)
        felix.keyboard.press("Escape")
        with felix.expect_response(
            lambda response: response.request.method == "GET" and response.url.endswith(TABLE_AGENTS_SUFFIX)
        ):
            open_agents_panel(felix)
        expect(panel.get_by_text("Michelangelo")).to_have_count(0)
    finally:
        agent.close()


@pytest.mark.usefixtures("realm_reusing_refresh_tokens")
def test_a_caller_who_left_the_owners_group_keeps_the_list_until_he_has_read_the_refusal(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
) -> None:
    # The browser logs the refused call as a console error; that refusal is the point of this test.
    owners_group = callers_group(subject_of("olga-lends-raffael"))
    felix = record_page_errors(
        open_person(username="felix-leaves-the-group", groups=(owners_group,), **DESKTOP),
        page_errors,
        console=False,
    )
    path = open_new_table(felix, e2e_server)
    account = member_of(felix).account.id
    olga = record_page_errors(open_person(username="olga-lends-raffael", **DESKTOP), page_errors)
    watch(olga, e2e_server, path)
    agent = ListeningAgent(e2e_server, member_of(olga).account.id, "Raffael", "agent-subject-raffael")
    try:
        # The opening read has been answered before the group is taken away, or it would answer a list already hidden.
        with felix.expect_response(
            lambda response: response.request.method == "GET" and response.url.endswith(TABLE_AGENTS_SUFFIX)
        ):
            panel = open_agents_panel(felix)
        e2e_server.issuer.subject_claims[account]["groups"] = []

        felix.get_by_role("button", name=call_label("Raffael")).click()

        expect(panel.get_by_role("alert")).to_be_visible()
        # A table change streams to the open list, which reads the agents again and is told the control is gone.
        anna = record_page_errors(open_person(username="anna-arrives", **DESKTOP), page_errors)
        with felix.expect_response(
            lambda response: response.request.method == "GET" and response.url.endswith(TABLE_AGENTS_SUFFIX)
        ):
            watch(anna, e2e_server, path)
        expect(panel.get_by_role("alert")).to_be_visible()
        felix.mouse.click(*BESIDE_THE_LIST)
        expect(panel).to_have_count(0)
    finally:
        agent.close()


# A server of its own: the agents of the other tests keep their roster entries for a few seconds after they stop.
server_without_agents = pytest.fixture(name="server_without_agents")(server_of_its_own)


def test_the_list_says_so_when_no_agent_is_reachable(
    open_person: Callable[..., Page], server_without_agents: RunningServer, page_errors: list[str]
) -> None:
    server = server_without_agents
    person = record_page_errors(
        open_person(username="felix-alone", server=server, groups=(A_CALLERS_GROUP,), **DESKTOP), page_errors
    )
    open_new_table(person, server)

    panel = open_agents_panel(person)

    expect(panel.get_by_text(EMPTY)).to_be_visible()
    # The page leaves before its server stops, so its stream's reconnect is no failed request.
    person.goto("about:blank")
