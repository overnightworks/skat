import pytest

from skat.table.look_ids import DEFAULT_TABLE_STYLE
from skat.table.records import Refusal
from skat.web.style import TABLE_STYLE_SUFFIX
from skat.web.tables import TABLES_PATH
from tests.support.page_build import fixture_styles
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.web.support.presence import view_of_version
from tests.web.support.skat import streams_of, three_seated_and_a_watcher

pytestmark = pytest.mark.integration

STYLE_COMMAND_ID = "style-0001"
# The fixture build's style that no source names, and the one id the fixture build does not announce.
CHOSEN_STYLE = next(style for style in fixture_styles() if style != DEFAULT_TABLE_STYLE)
UNANNOUNCED_STYLE = "pokerkeller"


def choose(server, headers, table_id, style, *, command_id=STYLE_COMMAND_ID, **extra):
    answer = server.client.post(
        f"{TABLES_PATH}/{table_id}{TABLE_STYLE_SUFFIX}",
        json={"command_id": command_id, "style": style, **extra},
        headers={"origin": TEST_PUBLIC_ORIGIN, **headers},
    )
    server.client.cookies.clear()
    return answer


seated = pytest.fixture(name="seated")(three_seated_and_a_watcher)


class TestChoosingTheTablesStyle:
    def test_a_table_reads_the_default_style_until_a_member_chooses(self, server, seated):
        table_id, people = seated

        read = server.client.get(f"{TABLES_PATH}/{table_id}", headers=people[3][0])

        assert read.json()["style"] == DEFAULT_TABLE_STYLE

    def test_a_seated_member_chooses_and_every_page_at_the_table_reads_it_with_one_new_version(self, server, seated):
        table_id, people = seated
        before = server.store.tables[table_id]
        with streams_of(server, table_id, people) as streams:
            answer = choose(server, people[1][0], table_id, CHOSEN_STYLE)

            assert answer.status_code == 200, answer.text
            assert answer.headers["cache-control"] == "no-store"
            assert answer.json()["style"] == CHOSEN_STYLE
            for messages in streams:
                view = view_of_version(messages, before.version + 1)
                assert (view["style"], view["version"]) == (CHOSEN_STYLE, before.version + 1)

    def test_a_page_that_loads_afterwards_reads_the_style_too(self, server, seated):
        table_id, people = seated
        choose(server, people[2][0], table_id, CHOSEN_STYLE)

        read = server.client.get(f"{TABLES_PATH}/{table_id}", headers=people[3][0])

        assert read.json()["style"] == CHOSEN_STYLE

    def test_a_member_chooses_the_default_again(self, server, seated):
        table_id, people = seated
        choose(server, people[0][0], table_id, CHOSEN_STYLE)

        answer = choose(server, people[1][0], table_id, DEFAULT_TABLE_STYLE, command_id="style-0002")

        assert answer.json()["style"] == DEFAULT_TABLE_STYLE

    def test_a_watcher_is_refused_and_the_table_stays_as_it_was(self, server, seated):
        table_id, people = seated
        before = server.store.tables[table_id]

        answer = choose(server, people[3][0], table_id, CHOSEN_STYLE)

        assert (answer.status_code, answer.json()["reason"]) == (409, Refusal.NOT_SEATED)
        assert server.store.tables[table_id] == before

    def test_the_style_already_chosen_is_accepted_and_changes_nothing(self, server, seated):
        table_id, people = seated
        choose(server, people[0][0], table_id, CHOSEN_STYLE)
        chosen = server.store.tables[table_id]

        again = choose(server, people[1][0], table_id, CHOSEN_STYLE, command_id="style-other-tab")

        assert again.status_code == 200, again.text
        assert server.store.tables[table_id] == chosen

    def test_a_retry_with_the_same_command_answers_the_same_and_writes_once(self, server, seated):
        table_id, people = seated
        first = choose(server, people[0][0], table_id, CHOSEN_STYLE)
        version = server.store.tables[table_id].version

        retry = choose(server, people[0][0], table_id, CHOSEN_STYLE)

        assert retry.json() == first.json()
        assert server.store.tables[table_id].version == version

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param({"style": UNANNOUNCED_STYLE}, id="a-style-no-manifest-announces"),
            pytest.param({"style": None}, id="no-style"),
            pytest.param({"style": CHOSEN_STYLE, "seat": 1}, id="names-a-chair"),
        ],
    )
    def test_refuses_a_malformed_request_and_writes_nothing(self, server, seated, body):
        table_id, people = seated
        before = server.store.tables[table_id]

        answer = server.client.post(
            f"{TABLES_PATH}/{table_id}{TABLE_STYLE_SUFFIX}",
            json={"command_id": STYLE_COMMAND_ID, **body},
            headers={"origin": TEST_PUBLIC_ORIGIN, **people[0][0]},
        )

        assert answer.status_code == 422
        assert server.store.tables[table_id] == before

    def test_a_signed_out_request_changes_nothing(self, server, seated):
        table_id, _ = seated
        before = server.store.tables[table_id]

        answer = choose(server, {}, table_id, CHOSEN_STYLE)

        assert answer.status_code == 401
        assert server.store.tables[table_id] == before
