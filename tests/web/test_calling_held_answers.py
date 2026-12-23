"""The callers groups of a session's person are read once for the display and held, never per render; a call reads the
issuer fresh and replaces what is held; what is held is dropped once the session cap has passed.
"""

import asyncio

import pytest
from agents.calling import callers_group
from starlette.requests import Request
from webauth.oidc_login import AccessTokenRefusal, AccessTokenRefusalReason

from skat.web.calling import DISPLAY_REFUSAL_HOLD, CallerGroups
from tests.support.in_memory_held_answers import InMemoryHeldAnswers
from tests.support.sign_in_settings import A_CALLERS_GROUP
from tests.support.signed_in import signed_in_member
from tests.web.support.calling import call, listening, only_row, person, read_control, refresh_grants
from tests.web.support.changes import RecordedChanges
from tests.web.support.skat import Skat, streams_of

pytestmark = pytest.mark.integration

NOVA = "agent-nova"


@pytest.fixture
def changes():
    return RecordedChanges()


@pytest.fixture
def held_answers(time):
    return InMemoryHeldAnswers(time.clock)


@pytest.fixture
def skat(hold, issuer, time, changes, held_answers):
    issuer.revoke_refresh_tokens = False
    skat = Skat(
        lambda: hold,
        issuer_calls=issuer.calls,
        chair_clock=time.clock,
        chair_scheduler=time,
        now=time.moment,
        pod={"held_answers": held_answers, "resource_changes": changes.wired},
    )
    with skat.client:
        yield skat


@pytest.fixture
def felix(skat, issuer):
    """A person who holds an owner's group, and so sees the control though no agent listens."""
    return person(skat, issuer, groups=(A_CALLERS_GROUP,))


@pytest.fixture
def table_id(skat, felix):
    return skat.opened_table(felix.headers)


@pytest.fixture
def watching(skat, felix, table_id):
    with streams_of(skat, table_id, [(felix.headers, None)]):
        yield


@pytest.mark.usefixtures("watching")
class TestTheDisplayReadsTheGroupsOncePerSession:
    def test_the_first_control_read_of_a_session_reads_them_and_every_further_one_none(
        self, skat, issuer, felix, table_id
    ):
        reads = [read_control(skat, felix, table_id).json()["shown"] for _ in range(3)]

        assert (reads, refresh_grants(issuer)) == ([True] * 3, 1)

    def test_every_session_of_a_person_has_its_own_answer(self, skat, issuer, felix, table_id):
        second_device = person(skat, issuer)
        with streams_of(skat, table_id, [(second_device.headers, None)]):
            read_control(skat, felix, table_id)
            read_control(skat, second_device, table_id)

        assert refresh_grants(issuer) == 2

    def test_a_refused_first_read_shows_no_control_and_is_held_for_five_minutes_then_read_again(
        self, skat, issuer, time, felix, table_id
    ):
        honoured = dict(issuer.refresh_tokens)
        issuer.end_sso_session()
        refused = read_control(skat, felix, table_id).json()["shown"]
        issuer.refresh_tokens.update(honoured)
        time.now += DISPLAY_REFUSAL_HOLD.total_seconds() - 1
        held = read_control(skat, felix, table_id).json()["shown"]
        requests_while_held = refresh_grants(issuer)
        time.now += 1
        read_again = read_control(skat, felix, table_id).json()["shown"]

        assert (refused, held, requests_while_held) == (False, False, 1)
        assert (read_again, refresh_grants(issuer)) == (True, 2)

    def test_a_call_reads_afresh_and_its_answer_replaces_the_held_one(self, skat, issuer, felix, table_id):
        owner = person(skat, issuer)
        issuer.subject_claims[felix.id]["groups"] = [callers_group(owner.id)]
        with streams_of(skat, table_id, [(owner.headers, None)]), listening(skat, issuer, owner, "Nova", NOVA):
            key = only_row(skat, felix, table_id)["key"]
            issuer.subject_claims[felix.id]["groups"] = []

            call(skat, felix, table_id, key)
            shown = read_control(skat, felix, table_id).json()["shown"]

        assert (shown, refresh_grants(issuer)) == (False, 2)

    def test_a_restarted_app_keeps_the_held_answer_and_lists_an_agent_after_its_next_listen(
        self, skat, issuer, hold, held_answers, felix, table_id
    ):
        with listening(skat, issuer, felix, "Nova", NOVA):
            only_row(skat, felix, table_id)
        restarted = Skat(
            lambda: hold,
            store=skat.store,
            stores=skat.stores,
            issuer_calls=issuer.calls,
            pod={"held_answers": held_answers, "resource_changes": RecordedChanges().wired},
        )

        with restarted.client, streams_of(restarted, table_id, [(felix.headers, None)]):
            before = read_control(restarted, felix, table_id).json()
            with listening(restarted, issuer, felix, "Nova", NOVA):
                after = read_control(restarted, felix, table_id).json()

        assert (before, [row["name"] for row in after["rows"]]) == (
            {"shown": True, "full": False, "rows": []},
            ["Nova"],
        )
        assert refresh_grants(issuer) == 1


class FakeGroups:
    """The issuer's answer to a read of one session's groups, and how many reads were asked."""

    def __init__(self, answer):
        self.answer = answer
        self.reads = 0

    async def of_session(self, session_id):
        self.reads += 1
        return self.answer


def request_of(skat):
    """A request carrying the cookie of a new session, and that session's id."""
    member = signed_in_member(skat.stores, skat.config)
    request = Request({"type": "http", "headers": [(b"cookie", member.session.cookie_header.encode())]})
    return request, member.session.session_id


def displayed(held, *requests):
    async def read():
        return [await held.displayed(request) for request in requests]

    return asyncio.run(read())


class TestTheGroupsHeldForTheSessionCap:
    @pytest.fixture(params=[frozenset({A_CALLERS_GROUP}), frozenset()], ids=["a-callers-group", "no-group"])
    def groups(self, request):
        return FakeGroups(request.param)

    @pytest.fixture
    def now(self):
        return [0.0]

    @pytest.fixture
    def held_answers(self, now):
        return InMemoryHeldAnswers(lambda: now[0])

    @pytest.fixture
    def cap(self, skat):
        return skat.config.session_lifetime.absolute_max_age_seconds

    @pytest.fixture
    def caller_groups(self, skat, groups, held_answers):
        return CallerGroups(groups, skat.config, held_answers)

    def test_is_read_again_once_the_cap_has_passed(self, skat, caller_groups, groups, now, cap):
        ended, _ = request_of(skat)
        other, _ = request_of(skat)
        displayed(caller_groups, ended)
        now[0] = cap - 1
        displayed(caller_groups, other)
        now[0] = cap

        displayed(caller_groups, ended, other)

        assert groups.reads == 3

    def test_is_kept_while_the_cap_has_not_passed(self, skat, caller_groups, groups, now, cap):
        standing, _ = request_of(skat)
        other, _ = request_of(skat)
        displayed(caller_groups, standing, other)
        now[0] = cap - 1

        displayed(caller_groups, standing, other)

        assert groups.reads == 2

    def test_is_held_from_the_read_that_made_it_not_from_the_start(self, skat, caller_groups, groups, now, cap):
        late, _ = request_of(skat)
        now[0] = 1000
        displayed(caller_groups, late)
        now[0] = 1000 + cap - 1

        displayed(caller_groups, late)

        assert groups.reads == 1


class TestWhatTheDisplayHolds:
    def test_is_the_groups_that_may_name_an_owner_while_a_read_at_the_act_gives_every_group(self, skat):
        others = {"/skat-players", A_CALLERS_GROUP.rpartition("/")[0], f"{A_CALLERS_GROUP}/within"}
        read = frozenset({A_CALLERS_GROUP, *others})
        caller_groups = CallerGroups(FakeGroups(read), skat.config, InMemoryHeldAnswers(lambda: 0.0))
        request, _ = request_of(skat)

        fresh = asyncio.run(caller_groups.fresh(request))

        assert (fresh, displayed(caller_groups, request)) == (read, [frozenset({A_CALLERS_GROUP})])


class TestARefusedRead:
    @pytest.mark.parametrize("reason", list(AccessTokenRefusalReason))
    def test_counts_as_no_group_at_the_display_and_is_handed_on_by_a_call_whatever_the_reason(self, skat, reason):
        groups = FakeGroups(AccessTokenRefusal(reason))
        held = CallerGroups(groups, skat.config, InMemoryHeldAnswers(lambda: 0.0))
        request, _ = request_of(skat)

        assert displayed(held, request) == [frozenset()]
        assert asyncio.run(held.fresh(request)) == AccessTokenRefusal(reason)
