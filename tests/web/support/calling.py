"""A person who calls agents, the agents that listen for it, the control's routes and the table fixtures for them."""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from agents.calling import callers_group
from starlette.concurrency import run_in_threadpool

from skat.table.records import TableId
from skat.web.calling import (
    TABLE_AGENT_CALL_SUFFIX,
    TABLE_AGENT_SEND_AWAY_SUFFIX,
    TABLE_AGENTS_SUFFIX,
)
from skat.web.tables import TABLES_PATH
from tests.support.attendance import streaming
from tests.support.sign_in_settings import MCP_GROUP, TEST_PUBLIC_ORIGIN
from tests.support.signed_in import new_account
from tests.web.support.agent import Agent
from tests.web.support.changes import RecordedChanges
from tests.web.support.member_client import MemberClient
from tests.web.support.skat import FETCH, running_skat, streams_of


@dataclass(frozen=True)
class Person:
    """A signed-in person: the headers of their session and their account id."""

    headers: dict[str, str]
    id: str


def person(skat, issuer, *, groups=(), refresh_token=True) -> Person:
    """A member whose session holds a refresh token the issuer honours, and whose groups the issuer reports."""
    account = new_account(skat.stores)
    token = issuer.refresh_token_for(account.id) if refresh_token else None
    headers, account = skat.member(account, refresh_token=token)
    issuer.subject_claims[account.id]["groups"] = list(groups)
    return Person(headers, account.id)


def join_callers_of(issuer, who, *owners):
    """The realm puts `who` into the callers group of each of `owners`, and into no other group."""
    issuer.subject_claims[who.id]["groups"] = [callers_group(owner.id) for owner in owners]


def refresh_grants(issuer):
    """Every refresh grant the issuer was asked for, the refused ones too."""
    return len([request for request in issuer.requests if request.form["grant_type"] == "refresh_token"])


def control_path(table_id):
    return f"{TABLES_PATH}/{table_id}{TABLE_AGENTS_SUFFIX}"


def read_control(skat, who, table_id, **headers):
    return skat.client.get(control_path(table_id), headers={**who.headers, **headers})


def call(skat, who, table_id, key):
    return skat.client.post(
        f"{control_path(table_id)}/{key}{TABLE_AGENT_CALL_SUFFIX}",
        headers={"origin": TEST_PUBLIC_ORIGIN, **who.headers, **FETCH},
    )


def send_away(skat, who, table_id, key, command_id="command-send-away"):
    return skat.client.post(
        f"{control_path(table_id)}/{key}{TABLE_AGENT_SEND_AWAY_SUFFIX}",
        json={"command_id": command_id},
        headers={"origin": TEST_PUBLIC_ORIGIN, **who.headers, **FETCH},
    )


def only_row(skat, who, table_id):
    rows = read_control(skat, who, table_id).json()["rows"]
    assert len(rows) == 1, rows
    return rows[0]


@contextmanager
def listening(skat, issuer, owner, name, subject):
    """The agent `name` of `owner`, listening on its standing as a runner does, for as long as the block runs."""
    session = MemberClient(skat, issuer, subject, agent_owner=owner.id, agent_name=name)
    with session.connected() as connected, connected.listening():
        yield Agent(skat, issuer, subject, agent_owner=owner.id, agent_name=name)


def invitations_of(agent):
    return [standing for standing in json.loads(agent.standing())["standings"] if standing["state"] == "invited"]


def offer_of(agent):
    """The agent's only open invitation as `accept` takes it."""
    (standing,) = invitations_of(agent)
    return SimpleNamespace(id=standing["invitation"]["id"], epoch=standing["invitation"]["epoch"])


def seat_of_nobody_but(skat, table_id, count):
    """`count` more people sit down at the table."""
    for seat in range(2, 2 + count):
        skat.sit(skat.member()[0], table_id, seat, command_id=f"command-sit-{seat}")
    skat.client.cookies.clear()


class CallingTable:
    """The fixtures of a member who calls agents at a table of their own; a test class inherits them."""

    @pytest.fixture
    def changes(self):
        return RecordedChanges()

    @pytest.fixture
    def skat(self, hold, issuer, time, changes):
        yield from running_skat(hold, issuer, time, pod={"resource_changes": changes.wired})

    @pytest.fixture
    def felix(self, skat, issuer):
        return person(skat, issuer)

    @pytest.fixture
    def table_id(self, skat, felix):
        """A table Felix opened and sits at."""
        return skat.opened_table(felix.headers)

    @pytest.fixture
    def watching(self, skat, felix, table_id):
        """Felix has an open stream on his table."""
        with streams_of(skat, table_id, [(felix.headers, None)]):
            yield


async def inviting(skat, table_id, facts):
    return await run_in_threadpool(skat.tables.invite_agent, TableId(table_id), facts, streaming())


def a_person(skat, issuer):
    return Agent(skat, issuer, skat.member()[1].id, agent_owner=None, agent_name=None, groups=[MCP_GROUP])


def chair_two(skat, table_id):
    return skat.store.tables[table_id].chairs[1].occupant
