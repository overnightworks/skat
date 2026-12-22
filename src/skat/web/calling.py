"""A person calls an agent to a table or sends one away: the control's rows, the call, the send-away, the roster of
listening agents and the held groups of a session's person.

`agents.calling` decides who may call which agent, which agent is here, what the control shows, the row keys and the
kit's reason tokens; this module gathers the facts of a call (who is at the table, which agents listen, the person's
realm groups), runs that decision through `TableService` and maps its refusals onto the tokens. Every route here is a
person's act and no agent's tool, and every one runs on the event loop.

The roster is read from what every pod shares, at each control: an agent is listed while the place store says it
listens on its standing under the issuer, which holds it until the library's `LISTEN_ALLOWANCE_SECONDS` after its last
listen ended, and the record of its name and owner stands, which is written at each call of the agent and expires a
lease after the last. Two agents of one owner with one name are two rows. A row's key is derived from the session
secret and the agent's account, so every pod gives and accepts the same key whether or not the agent listens. Whoever
holds the session secret can map row keys to accounts, which is a lesser power than forging a session. Held per
session, in what every pod shares, are the person's groups that may name an agent's owner: the display never reads the
issuer per render and may be stale, and a call or a send-away is decided on the groups read fresh at the act.
"""

from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Final, Literal, Protocol

import structlog
from agents import calling as core
from agents.member import STANDING_URI
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from webauth.dependencies import session_id_from_request
from webauth.oidc_login import AccessTokenRefusal

from skat.engine.narrowing import present
from skat.table.member_place import CallFacts, EndedRow
from skat.table.records import Decision, EndedTable, SendAway, TableId
from skat.table.service import CommandIdReusedError
from skat.web.mcp import Exclusion, excluded
from skat.web.tables import TABLES_PATH, CommandRequest, actor_of

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from agents.mcp_server import MemberLeases
    from agents.tools import Principal
    from webauth.config import WebAuthConfig
    from webauth.session_groups import SessionGroups

    from skat.table.member_place import CallOffer
    from skat.table.rules import Attendance
    from skat.table.service import TableService
    from skat.web.presence import Presence

# The control, its call and its send-away: `TABLES_PATH/{table_id}` plus the first, and plus `/agents/{key}` and the
# second or the third.
TABLE_AGENTS_SUFFIX: Final = "/agents"
TABLE_AGENT_CALL_SUFFIX: Final = "/call"
TABLE_AGENT_SEND_AWAY_SUFFIX: Final = "/send-away"
# How long a read of the groups the issuer refused counts as no groups before the next control read asks again.
DISPLAY_REFUSAL_HOLD: Final = timedelta(minutes=5)
NO_TABLE_DETAIL: Final = "table not found"

LISTENING_READ_FAILED_EVENT: Final = "agent_listening_read.failed"

logger = structlog.get_logger()


class AvailableAgentRowAnswer(BaseModel):
    """An agent the person may call; `key` is opaque and the same in every state of the row."""

    key: str
    name: str
    state: Literal[core.OfferState.AVAILABLE]
    outcome: None
    ends_in_seconds: None


class InvitingAgentRowAnswer(BaseModel):
    """An agent the person called and who has not answered yet, which says in whole seconds on the server's clock how
    long its invitation stays open.
    """

    key: str
    name: str
    state: Literal[core.OfferState.INVITING]
    outcome: None
    ends_in_seconds: int


class HereAgentRowAnswer(BaseModel):
    """An agent seated at the table, whom the person may send away."""

    key: str
    name: str
    state: Literal[core.OfferState.HERE]
    outcome: None
    ends_in_seconds: None


class EndedAgentRowAnswer(BaseModel):
    """The person's own call that ended without a seat, with how it ended and whether the agent may be called again
    once the outcome has been read: the room, the owner or a person at the table who has not said yes to agents may
    stand in the way.
    """

    key: str
    name: str
    state: Literal["ended"]
    outcome: core.ControlOutcome
    ends_in_seconds: None
    may_call_again: bool


# One agent the person may call or send away; the four shapes keep every key in this order.
AgentRowAnswer = AvailableAgentRowAnswer | InvitingAgentRowAnswer | HereAgentRowAnswer | EndedAgentRowAnswer
_OPEN_ROW_MODELS: Final[Mapping[core.ControlRowState, type[AgentRowAnswer]]] = {
    core.ControlRowState.AVAILABLE: AvailableAgentRowAnswer,
    core.ControlRowState.INVITING: InvitingAgentRowAnswer,
    core.ControlRowState.HERE: HereAgentRowAnswer,
}


class AgentControlAnswer(BaseModel):
    """The person's control: whether it is shown at all, whether the table has no free chair, and its rows."""

    shown: bool
    full: bool
    rows: list[AgentRowAnswer]


class CallRefusalAnswer(BaseModel):
    """A call or a send-away that changed nothing, as one of the control's five reasons."""

    reason: core.ControlRefusal


class SendAwayRequest(CommandRequest):
    """The body of a send-away: only its retry key."""


@dataclass(frozen=True)
class RosterEntry:
    """A listening agent as its record states it, and the key the page holds for it."""

    key: str
    name: str
    owner: str


class AgentRoster:
    """The agents that listen on their standing right now, by account, read from the place store and the agents'
    leases every pod shares; nothing of it is kept in this process.
    """

    def __init__(
        self,
        listeners: Callable[[str], Awaitable[frozenset[Principal]]],
        issuer: str,
        leases: MemberLeases,
        signing_key: bytes,
    ) -> None:
        self._listeners = listeners
        self._issuer = issuer
        self._leases = leases
        self._signing_key = signing_key

    async def entries(self) -> dict[str, RosterEntry]:
        """One entry per listening agent whose lease keeps its name and owner; none while a store cannot answer."""
        try:
            listening = await self._listeners(STANDING_URI)
            agents = sorted(
                (principal for principal in listening if principal.iss == self._issuer),
                key=lambda principal: principal.sub,
            )
            facts = await self._leases.facts(agents)
        except Exception as failure:
            # An agent whose listen or facts cannot be read is not offered, and the next control read asks again.
            logger.warning(LISTENING_READ_FAILED_EVENT, error_type=type(failure).__name__)
            return {}
        return {
            principal.sub: RosterEntry(self.key_of(principal.sub), facts[principal].name, facts[principal].owner)
            for principal in agents
            if principal in facts
        }

    def key_of(self, account_id: str) -> str:
        """The agent's key: the same on every pod that has the session secret, and the account's own at every state of
        its row.
        """
        return core.row_key(self._signing_key, account_id)


class HeldAnswers(Protocol):
    """The groups held for sessions, which every pod reads and which lapse on their own."""

    async def held(self, session_id: str) -> frozenset[str] | None:
        """The groups held for the session, None when none are held."""
        ...

    async def hold(self, session_id: str, *, groups: frozenset[str], seconds: float) -> None:
        """Hold the groups for the session for `seconds`, replacing the ones held."""
        ...


def _callers_groups(groups: frozenset[str]) -> frozenset[str]:
    """The groups that may name an agent's owner, by agents' own test: all that the display needs to hold."""
    return frozenset(group for group in groups if core.holds_a_callers_group(frozenset({group})))


class CallerGroups:
    """The groups of a session's person: the ones that may name an agent's owner held per session for the display, and
    a fresh read of the issuer at each act, which replaces what is held. They are held for the session cap, the longest
    a session stands, so they lapse with the session. A read the issuer refused is held as no groups for
    `DISPLAY_REFUSAL_HOLD` at the display and replaces nothing at an act.
    """

    def __init__(self, groups: SessionGroups, web_auth: WebAuthConfig, held_answers: HeldAnswers) -> None:
        self._groups = groups
        self._web_auth = web_auth
        self._held_answers = held_answers

    async def displayed(self, request: Request) -> frozenset[str]:
        """The held groups, read once for the session when none are held."""
        session_id = self._session_id(request)
        held = await self._held_answers.held(session_id)
        if held is not None:
            return held
        answer = await self._groups.of_session(session_id)
        if isinstance(answer, AccessTokenRefusal):
            seconds = DISPLAY_REFUSAL_HOLD.total_seconds()
            await self._held_answers.hold(session_id, groups=frozenset(), seconds=seconds)
            return frozenset()
        return await self._hold(session_id, answer)

    async def fresh(self, request: Request) -> frozenset[str] | AccessTokenRefusal:
        """The issuer's answer now; groups read replace the held ones, a refusal leaves them as they are."""
        session_id = self._session_id(request)
        answer = await self._groups.of_session(session_id)
        if not isinstance(answer, AccessTokenRefusal):
            await self._hold(session_id, answer)
        return answer

    async def _hold(self, session_id: str, groups: frozenset[str]) -> frozenset[str]:
        kept = _callers_groups(groups)
        session_cap = self._web_auth.session_lifetime.absolute_max_age_seconds
        await self._held_answers.hold(session_id, groups=kept, seconds=session_cap)
        return kept

    def _session_id(self, request: Request) -> str:
        # The session gate refuses a request without a session before a route runs.
        return present(session_id_from_request(request, self._web_auth))


def _facts_of(
    account: str,
    entry: RosterEntry,
    *,
    viewer: str,
    viewer_present: bool,
    streams: frozenset[str],
    viewer_groups: frozenset[str],
) -> CallFacts:
    return CallFacts(
        viewer_account=viewer,
        viewer_present=viewer_present,
        viewer_groups=viewer_groups,
        agent_account=account,
        agent_listens=True,
        owner_account=entry.owner,
        owner_present=entry.owner in streams,
    )


@dataclass(frozen=True)
class _Offered:
    """An agent of the control with the key of its row and what the person's call to it comes to."""

    account: str
    key: str
    name: str
    offer: CallOffer


@dataclass(frozen=True)
class _Offers:
    """The agents of the control, the facts of the call to each one the roster lists, and what the control shows."""

    rows: list[_Offered]
    calls: Mapping[str, CallFacts]
    control: core.ControlView
    attendance: Attendance


def _row_of(offered: _Offered) -> AgentRowAnswer | None:
    offer = offered.offer
    match offer.row:
        case None:
            return None
        case EndedRow(outcome=outcome):
            return EndedAgentRowAnswer(
                key=offered.key,
                name=offered.name,
                state="ended",
                outcome=outcome,
                ends_in_seconds=None,
                may_call_again=core.calls_again(core.Offer(answer=offer.answer)),
            )
        case open_row:
            return _OPEN_ROW_MODELS[open_row].model_validate(
                {
                    "key": offered.key,
                    "name": offered.name,
                    "state": open_row,
                    "outcome": None,
                    "ends_in_seconds": offer.ends_in_seconds,
                }
            )


def _table_of(table_id: str) -> TableId:
    parsed = TableId.parse(table_id)
    if parsed is None:
        raise HTTPException(status_code=404, detail=NO_TABLE_DETAIL)
    return parsed


@dataclass(frozen=True)
class _Calling:
    """The facts, the control, the call and the send-away of the person routes, over one app's service, presence,
    roster and caller groups.
    """

    tables: TableService
    presence: Presence
    roster: AgentRoster
    caller_groups: CallerGroups

    async def _is_at_the_table(self, request: Request, table_id: TableId) -> bool:
        attendance = await self.presence.attendance(table_id.value)
        accounts = await run_in_threadpool(self.tables.accounts_at_the_table, table_id, attendance)
        return actor_of(request).account_id in accounts

    async def _groups_at_the_act(self, request: Request, *, at_the_table: bool) -> frozenset[str] | AccessTokenRefusal:
        """The person's groups read fresh for an act; a person who is not at the table is refused whatever they hold,
        so they cost no read of the issuer.
        """
        return await self.caller_groups.fresh(request) if at_the_table else frozenset()

    async def _offered(
        self, request: Request, table_id: TableId, *, viewer_groups: frozenset[str]
    ) -> _Offers | EndedTable:
        """Every agent of the control, the roster's first and then the seated agents it does not hold, from one read of
        the table; what stays of the table when it ended.
        """
        viewer = actor_of(request).account_id
        attendance = await self.presence.attendance(table_id.value)
        streams = attendance.streams
        viewer_present = viewer in await run_in_threadpool(self.tables.accounts_at_the_table, table_id, attendance)
        listening = await self.roster.entries()
        calls = {
            account: _facts_of(
                account,
                entry,
                viewer=viewer,
                viewer_present=viewer_present,
                streams=streams,
                viewer_groups=viewer_groups,
            )
            for account, entry in listening.items()
        }
        offers = await run_in_threadpool(
            self.tables.offers_at,
            table_id,
            list(calls.values()),
            attendance,
            viewer_account=viewer,
            viewer_present=viewer_present,
            viewer_groups=viewer_groups,
        )
        if offers is None:
            raise HTTPException(status_code=404, detail=NO_TABLE_DETAIL)
        if isinstance(offers, EndedTable):
            return offers
        listed = [
            _Offered(account, entry.key, entry.name, offer)
            for (account, entry), offer in zip(listening.items(), offers.listed, strict=True)
        ]
        seated = [
            _Offered(seated.account, self.roster.key_of(seated.account), seated.name, seated.offer)
            for seated in offers.seated
        ]
        return _Offers(listed + seated, calls, offers.control, attendance)

    async def _live_offered(self, request: Request, table_id: TableId, *, viewer_groups: frozenset[str]) -> _Offers:
        """The control's agents for an act, which an ended table refuses as one that is not there."""
        offered = await self._offered(request, table_id, viewer_groups=viewer_groups)
        if isinstance(offered, EndedTable):
            raise HTTPException(status_code=404, detail=NO_TABLE_DETAIL)
        return offered

    async def control_of(self, request: Request, table_id: TableId) -> AgentControlAnswer:
        at_the_table = await self._is_at_the_table(request, table_id)
        viewer_groups = await self.caller_groups.displayed(request) if at_the_table else frozenset[str]()
        offered = await self._offered(request, table_id, viewer_groups=viewer_groups)
        if isinstance(offered, EndedTable):
            # A page's read races the table's end, which reaches the page through its stream: the read is answered,
            # not refused, so the browser logs no failed request for an end the person did not cause.
            return AgentControlAnswer(shown=False, full=False, rows=[])
        rows = [row for agent in offered.rows if (row := _row_of(agent))]
        return AgentControlAnswer(shown=offered.control.shown, full=offered.control.full, rows=rows)

    async def call_of(self, request: Request, table_id: TableId, key: str) -> core.ControlRefusal | None:
        """What the call comes to. The person's groups are read fresh once, before anything is decided, and the
        service decides again on them under the table's lock.
        """
        at_the_table = await self._is_at_the_table(request, table_id)
        viewer_groups = await self._groups_at_the_act(request, at_the_table=at_the_table)
        if isinstance(viewer_groups, AccessTokenRefusal):
            return core.ControlRefusal.TRY_AGAIN
        offered = await self._live_offered(request, table_id, viewer_groups=viewer_groups)
        chosen = next((agent for agent in offered.rows if agent.key == key), None)
        if chosen is None:
            return core.ControlRefusal.AGENT_UNAVAILABLE
        answer = chosen.offer.answer
        if answer is core.OfferState.INVITING:
            return None
        if answer is core.OfferState.HERE:
            return core.ControlRefusal.AGENT_UNAVAILABLE
        if isinstance(answer, core.InviteRefusal):
            return core.control_refusal(answer)
        written = await run_in_threadpool(
            self.tables.invite_agent, table_id, offered.calls[chosen.account], offered.attendance
        )
        if written is None:
            raise HTTPException(status_code=404, detail=NO_TABLE_DETAIL)
        return core.control_refusal(written) if isinstance(written, core.InviteRefusal) else None

    async def send_away_of(
        self, request: Request, table_id: TableId, key: str, command_id: str
    ) -> core.ControlRefusal | None:
        """What the send-away comes to. For a person at the table, an outcome stored under the command id answers
        first, so a retry replays it though the groups cannot be read or the right is gone. Else core decides it as it
        decides the row, on the groups read fresh, and the service decides under the table's lock whether the agent
        still holds a chair and the person may send it away. A read the issuer refused counts as no groups, so the
        owner the chair stores for the agent still may and anyone else is told to try again. An agent that is not here
        is no new act, but a command id the person used for it already replays its answer, as long as no other request
        used the id.
        """
        at_the_table = await self._is_at_the_table(request, table_id)
        if at_the_table:
            stored = await self._stored_send_away(request, table_id, key, command_id)
            if stored is not None:
                return _replay_answer(stored)
        fresh = await self._groups_at_the_act(request, at_the_table=at_the_table)
        viewer_groups = frozenset[str]() if isinstance(fresh, AccessTokenRefusal) else fresh
        sendable = await self._sendable(request, table_id, key, viewer_groups=viewer_groups)
        if sendable is core.ControlRefusal.NOT_ALLOWED and isinstance(fresh, AccessTokenRefusal):
            return core.ControlRefusal.TRY_AGAIN
        if sendable is core.ControlRefusal.AGENT_UNAVAILABLE:
            stored = await self._stored_send_away(request, table_id, key, command_id)
            return sendable if stored is None else _replay_answer(stored)
        if not isinstance(sendable, _Offered):
            return sendable
        command = SendAway(command_id, table_id.value, sendable.account)
        attendance = await self.presence.attendance(table_id.value)
        try:
            sent = await run_in_threadpool(self.tables.send_away, actor_of(request), command, attendance, viewer_groups)
        except CommandIdReusedError:
            return core.ControlRefusal.TRY_AGAIN
        if sent is None:
            raise HTTPException(status_code=404, detail=NO_TABLE_DETAIL)
        if sent.refusal is not None:
            return core.ControlRefusal.AGENT_UNAVAILABLE
        self.presence.wake_table(table_id.value)
        return None

    async def _sendable(
        self, request: Request, table_id: TableId, key: str, *, viewer_groups: frozenset[str]
    ) -> _Offered | core.ControlRefusal:
        """The agent of the key exactly when core answers `here` for it; the person's own refusals keep their
        tokens and any other answer, an agent that holds no chair here, is `agent-unavailable`, never a call's reason.
        """
        offered = await self._live_offered(request, table_id, viewer_groups=viewer_groups)
        chosen = next((agent for agent in offered.rows if agent.key == key), None)
        if chosen is None:
            return core.ControlRefusal.AGENT_UNAVAILABLE
        answer = chosen.offer.answer
        if answer is core.OfferState.HERE:
            return chosen
        if answer is core.InviteRefusal.NOT_PRESENT or answer is core.InviteRefusal.NOT_A_MEMBER:
            return core.control_refusal(answer)
        return core.ControlRefusal.AGENT_UNAVAILABLE

    async def _stored_send_away(
        self, request: Request, table_id: TableId, key: str, command_id: str
    ) -> Decision | Literal[core.ControlRefusal.TRY_AGAIN] | None:
        """The outcome of the person's earlier send-away of the key's agent under the command id, None when the id is
        unused, try again when another request used it.
        """
        try:
            return await run_in_threadpool(
                self.tables.replayed_send_away,
                actor_of(request),
                command_id,
                table_id.value,
                lambda account: self.roster.key_of(account) == key,
            )
        except CommandIdReusedError:
            return core.ControlRefusal.TRY_AGAIN


def _replay_answer(
    stored: Decision | Literal[core.ControlRefusal.TRY_AGAIN],
) -> core.ControlRefusal | None:
    if not isinstance(stored, Decision):
        return stored
    return None if stored.refusal is None else core.ControlRefusal.AGENT_UNAVAILABLE


async def _answered(
    calling: _Calling, request: Request, table_id: TableId, refusal: core.ControlRefusal | None
) -> Response | AgentControlAnswer:
    """The viewer's control after an act that changed something, or the refusal of one that changed nothing."""
    if refusal is None:
        return await calling.control_of(request, table_id)
    answer = CallRefusalAnswer(reason=refusal)
    return JSONResponse(answer.model_dump(mode="json"), status_code=409, headers={"Cache-Control": "no-store"})


def _create_acts_router(calling: _Calling) -> APIRouter:
    router = APIRouter()

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_AGENTS_SUFFIX + "/{key}" + TABLE_AGENT_CALL_SUFFIX,
        response_model=AgentControlAnswer,
        responses={
            404: {"description": "No table has this id."},
            409: {"model": CallRefusalAnswer, "description": "The call changed nothing."},
        },
        openapi_extra=excluded(Exclusion.PERSON_ACT),
    )
    async def call_agent(
        table_id: str, key: str, request: Request, response: Response
    ) -> Response | AgentControlAnswer:
        """Call the agent of the row `key` to the table; the same call again changes nothing twice."""
        response.headers["Cache-Control"] = "no-store"
        parsed = _table_of(table_id)
        return await _answered(calling, request, parsed, await calling.call_of(request, parsed, key))

    @router.post(
        TABLES_PATH + "/{table_id}" + TABLE_AGENTS_SUFFIX + "/{key}" + TABLE_AGENT_SEND_AWAY_SUFFIX,
        response_model=AgentControlAnswer,
        responses={
            404: {"description": "No table has this id."},
            409: {"model": CallRefusalAnswer, "description": "The send-away changed nothing."},
        },
        openapi_extra=excluded(Exclusion.PERSON_ACT),
    )
    async def send_agent_away(
        table_id: str, key: str, body: SendAwayRequest, request: Request, response: Response
    ) -> Response | AgentControlAnswer:
        """Ask the agent of the row `key` to leave the table: its chair opens at once, in every phase of a hand, and
        the hand waits for a sitter. The same command id again changes nothing twice.
        """
        response.headers["Cache-Control"] = "no-store"
        parsed = _table_of(table_id)
        return await _answered(
            calling, request, parsed, await calling.send_away_of(request, parsed, key, body.command_id)
        )

    return router


def create_calling_router(
    tables: TableService, presence: Presence, roster: AgentRoster, caller_groups: CallerGroups
) -> APIRouter:
    calling = _Calling(tables, presence, roster, caller_groups)
    router = APIRouter()

    @router.get(
        TABLES_PATH + "/{table_id}" + TABLE_AGENTS_SUFFIX,
        responses={404: {"description": "No table has this id."}},
        openapi_extra=excluded(Exclusion.PERSON_ACT),
    )
    async def read_agents(table_id: str, request: Request, response: Response) -> AgentControlAnswer:
        """The viewer's control for calling agents: whether it is shown, and a row for each agent the viewer may call,
        has called and is waiting for, or may send away. A table that ended shows no control and has no row.
        """
        response.headers["Cache-Control"] = "no-store"
        return await calling.control_of(request, _table_of(table_id))

    router.include_router(_create_acts_router(calling))
    return router
