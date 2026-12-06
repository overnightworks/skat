from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import Page, expect

from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.people import WIDTHS, McpAgent
from tests.e2e.support.ramsch_stage import RamschStageTable

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SignedInMember

pytestmark = pytest.mark.e2e

THINKS = text(SOURCE_LANGUAGE, "table.thinks")


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_an_agent_on_turn_shows_denkt_at_its_chair_for_everyone(
    open_person: Callable[..., Page],
    e2e_server: RunningServer,
    member_of: Callable[[Page], SignedInMember],
    page_errors: list[str],
    form_factor: dict[str, Any],
) -> None:
    table = RamschStageTable(
        open_person,
        e2e_server,
        member_of,
        page_errors,
        form_factor,
        rule="jacks-stay",
        agent=McpAgent(e2e_server, f"agent-subject-ramsch-thinker-{form_factor['viewport']['width']}"),
    )
    agent_position = table.push_until_the_agent_is_on_turn()

    table.expect_the_turn_at(agent_position)
    for person in table.everyone:
        expect(person.get_by_text(THINKS, exact=True)).to_have_count(1)
        expect(table.chair(person, agent_position).get_by_text(THINKS, exact=True)).to_be_visible()

    table.reload_everyone()

    for person in table.everyone:
        expect(table.chair(person, agent_position).get_by_text(THINKS, exact=True)).to_be_visible()
