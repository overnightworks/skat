"""The server re-reads the stored end proposals every round while it serves; a failed read is logged by its type and the
next round reads again, and a stopped server asks for no further round.
"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from logline.testing import captured

from skat.table.service import TableService
from tests.support.unplayed_tables import UnplayedTables

pytestmark = pytest.mark.integration

EVENT = "end_answers_read.failed"


class Unreadable(TableService):
    reading = False

    def server_steps(self):
        steps = super().server_steps()
        pending_end_answers = steps.pending_end_answers

        def unreadable_pending_end_answers():
            if Unreadable.reading:
                raise ConnectionError("account-anna")
            return pending_end_answers()

        steps.pending_end_answers = unreadable_pending_end_answers
        return steps


@pytest.fixture
def unplayed(sign_in_settings):
    return UnplayedTables(sign_in_settings, Unreadable)


class TestTheEndAnswerRecovery:
    def test_a_failed_read_is_logged_by_its_type_and_the_next_round_is_asked_for(self, unplayed, monkeypatch):
        with TestClient(unplayed.app()) as client:
            ((_, round_),) = unplayed.scheduler.recoveries()
            monkeypatch.setattr(Unreadable, "reading", True)
            with captured("skat") as logs:
                client.portal.call(round_)

            assert len(unplayed.scheduler.recoveries()) == 2

        (line,) = logs.events(EVENT)
        assert line["error_type"] == "ConnectionError"
        logs.assert_no_secret("account-anna")

    def test_a_stopped_server_asks_for_no_further_round(self, unplayed):
        async def serve_and_stop():
            app = unplayed.app()
            async with app.router.lifespan_context(app):
                ((_, round_),) = unplayed.scheduler.recoveries()
            unplayed.scheduler.actions.clear()
            await round_()

        asyncio.run(serve_and_stop())

        assert unplayed.scheduler.recoveries() == []
