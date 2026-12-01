"""A table is a place an agent is a member of: its standing as a resource, the accept as the front's one tool that is
no route, and the signal that tells a listening agent its standing changed.

The standing is read from `TableService`, which derives it from the chairs an agent holds and the invitations to it;
the agent facts of the request's token decide who may read it, so a token without them, a person's, reads nothing even
for an account stored as an agent's. A listening agent whose lease has lapsed still presents its facts, so the signal
that its hold freed its chair or its table ended reaches it.

Each table in the standing as active is served as a view while the agent's lease runs: a revision, whether the table
waits for the agent and, while it does, the ask (`skat.web.ask_answer`) and no more of the table. While the table waits
for nothing from the agent the view rests: the resting revision, an empty state and no trace, whatever another seat
does. The revision of an ask is the table's version, the asks due for a seat the table waits for
(`skat.table.asking`) and the nudges that seat has had (`skat.table.nudging`). Only the agent seated there reads it, and
the signal that a table changed tells it after the commit; once the lease has lapsed the view is neither listed nor
read, so an open stream gets no more of it until the agent calls again. The answer to an act of the agent and the
refusal of one carry the ask the table holds for it after the act (`after_act`, `after_refusal`), so the agent need not
read the view to learn its next step.

The window beside the view holds the acts of the table's latest hand (`skat.table.acts`), each told as the view
tells it: a seat as its number, a card, a game and a word by the tokens of `skat.web.tables`. The commit that adds
an act tells the window and the view; the revision of the view alone moves with the asks and the nudges. A line and a
view carry the trace of the request that committed their act or version, as the table stored it, and none where the
table stored none; the trace at a read is the reader's own and is never used.

The asks follow from when the table began to wait, which `AskClock` (`skat.web.waits`) keeps in this process only.
Every touch of it runs on the event loop's thread, in the read of the view, which also schedules the pulses that tell
the awaited agent at each deadline; the signal of a commit, which runs on a worker thread, touches neither.
"""

from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, cast

import anyio.from_thread
import structlog
from agents.mcp_server import PersonRequest, PersonTool, ResourceChanges
from agents.mcp_server.route_call import ARGUMENTS_REFUSED_TEXT
from agents.member import (
    ACCEPT_INVITATION_TOOL,
    DECLINE_INVITATION_TOOL,
    SET_TURN_STATE_TOOL,
    STANDING_URI,
    AcceptInvitationArguments,
    AcceptInvitationRefusal,
    AcceptInvitationRefused,
    DeclineInvitationArguments,
    DeclineInvitationRefusal,
    DeclineInvitationRefused,
    MemberStanding,
    PlaceEntry,
    PlaceRef,
    PlaceView,
    PlaceWindow,
    SetTurnStateArguments,
    SetTurnStateRefusal,
    SetTurnStateRefused,
    Standing,
    StandingState,
    member_arguments,
    place_ref_from_view_uri,
    place_ref_from_window_uri,
    place_view_uri,
    place_window_uri,
)
from agents.tools import Principal, ToolDeclaration, ToolEffect, ToolOutcome, tool_parameters
from starlette.concurrency import run_in_threadpool
from starlette.requests import HTTPConnection
from webauth.middleware.bearer_gate import resource_person

from skat.engine.deal import Position, seats_from
from skat.engine.declaration import Announcement, Declaration
from skat.engine.kontra import Word
from skat.table.acts import Act, ActKind, Dealt, Played
from skat.table.asking import ASK_AGAIN_AFTER, ASKS_AGAIN, RESTING_REVISION, asks_due, revision_of
from skat.table.game_list import RamschResultView, ResultView
from skat.table.member_place import MOST_KEEP_DAYS, TABLE_PLACE_KIND, Acceptance
from skat.table.nudging import own_nudges
from skat.web.ask_answer import ACT_KIND_OF_TOOL, AfterActAnswer, AskAnswer, after_act_answer, ask_answer_of
from skat.web.declaration_tokens import ANNOUNCEMENT_TOKENS, GAME_TOKENS
from skat.web.mcp import token_carries_agent_facts
from skat.web.table_tokens import RANK_TOKENS, SUIT_TOKENS
from skat.web.tables import actor_for

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Collection, Coroutine, Iterable, Mapping

    from agents.mcp_server import MemberResources
    from agents.tools import JsonObject

    from skat.engine.cards import Card
    from skat.table.member_view import MemberActs, MemberView, ViewSignal
    from skat.table.nudging import NudgeState
    from skat.table.records import TableId
    from skat.table.service import TableService
    from skat.web.presence import Presence
    from skat.web.presence_roster import Present
    from skat.web.presence_scheduler import Scheduler
    from skat.web.waits import AskClock

NOBODY_NAME: Final = "Table"
SIGNAL_FAILED_EVENT: Final = "member_signal.failed"
ROSTER_UNREADABLE_EVENT: Final = "standing_roster.unreadable"
ROSTER_UNSETTLED_EVENT: Final = "standing_roster.unsettled"

logger = structlog.get_logger()

ACCEPT_INVITATION_DECLARATION: Final = ToolDeclaration(
    name=ACCEPT_INVITATION_TOOL,
    description=(
        "Accept an invitation from your standing: you take the chair you held in the running hand, or else the "
        "lowest-numbered free chair, at the Skat table and play there under your name. Pass the standing's place and "
        "the invitation's id and epoch. A refusal says why: the invitation no longer stands, the person you work for "
        "is not at the table, or no chair is free for you, the chair you held in the running hand being taken included."
    ),
    parameters=tool_parameters(AcceptInvitationArguments),
    effect=ToolEffect.SIDE_EFFECTING,
)

DECLINE_REASON_DESCRIPTION: Final = (
    "Why you decline: `busy` when you are at your own limit of how many places you are in at once."
)


def _decline_parameters() -> JsonObject:
    """The library's schema with the reason's description naming only the token it accepts."""
    parameters = tool_parameters(DeclineInvitationArguments)
    properties = cast("JsonObject", parameters["properties"])
    reason = cast("JsonObject", properties["reason"])
    return {**parameters, "properties": {**properties, "reason": {**reason, "description": DECLINE_REASON_DESCRIPTION}}}


DECLINE_INVITATION_DECLARATION: Final = ToolDeclaration(
    name=DECLINE_INVITATION_TOOL,
    description=(
        "Decline an invitation of your standing as busy; it ends at once and needs no lease. "
        "Refused as stale when it no longer stands."
    ),
    parameters=_decline_parameters(),
    effect=ToolEffect.SIDE_EFFECTING,
)


SET_TURN_STATE_DECLARATION: Final = ToolDeclaration(
    name=SET_TURN_STATE_TOOL,
    description=(
        "State at a table you sit at whether a turn of yours is running: thinking true when one starts, and after it "
        "ends none, or why your turns there stop. The table and the lobby carry it for your chair there until your "
        "next statement or until you leave the chair; thinking counts for a limited time only. It is refused as "
        "not_held when you hold no chair there."
    ),
    parameters=tool_parameters(SetTurnStateArguments),
    effect=ToolEffect.SIDE_EFFECTING,
)


def _refused(refusal: AcceptInvitationRefusal) -> ToolOutcome:
    return ToolOutcome(AcceptInvitationRefused(refused=refusal).model_dump_json(), is_error=True)


def _decline_refused(refusal: DeclineInvitationRefusal) -> ToolOutcome:
    return ToolOutcome(DeclineInvitationRefused(refused=refusal).model_dump_json(), is_error=True)


def streaming_in(present: Present | None) -> Mapping[str, frozenset[str]] | None:
    """Who streams at each table, as the table layer reads it: None while the roster is unsettled or unreadable
    (`present` None), since after a restart of the shared store it lists nobody until the streams renew, and reading
    that as nobody present would pause every dealt table.
    """
    if present is None:
        return None
    if present.settled:
        return present.by_table
    logger.warning(ROSTER_UNSETTLED_EVENT)
    return None


async def readable_present(presence: Presence) -> Present | None:
    """The one presence read, or None, logged, when it cannot be read: a busy agent is visible and harmless, while
    failing the read would block every place the agent holds.
    """
    try:
        return await presence.roster()
    except Exception as failure:
        logger.warning(ROSTER_UNREADABLE_EVENT, error_type=type(failure).__name__)
        return None


def _listed(standings: Iterable[Standing]) -> tuple[str, ...]:
    """The resources of a standing: the standing, and the window and the view of each place it says it serves one of."""
    served = [each.place for each in standings if each.serves_view]
    return (STANDING_URI, *(place_window_uri(place) for place in served), *(place_view_uri(place) for place in served))


_VALUE_TEXTS: Final = {
    ActKind.BID: "bids {}",
    ActKind.HOLD: "holds {}",
}
_FIXED_TEXTS: Final = {
    ActKind.PASS: "passes",
    ActKind.TAKE_SKAT: "takes the skat",
    ActKind.PUT_BACK: "puts two cards back",
    ActKind.PUSH: "pushes the skat on unseen",
    ActKind.GIVE_UP: "gives up the game",
    ActKind.SHORTEN: "shortens the game",
    ActKind.PLAY_OPEN: "plays open",
    ActKind.THROW_DOWN: "throws the cards down",
    ActKind.PASSED_IN: "ends the hand: all passed",
    ActKind.ABORTED: "ends the hand: the seats voted to abort it",
}


def _card_text(card: Card) -> str:
    return f"{SUIT_TOKENS[card.suit].value} {RANK_TOKENS[card.rank].value}"


def _cards_text(cards: Iterable[Card]) -> str:
    return ", ".join(_card_text(card) for card in cards)


def _deal_text(dealt: Dealt, own_seat: int) -> str:
    """The deal in words: the dealer, the position of every seat, the reader's own seat and the cards dealt to it."""
    seats = seats_from(dealt.dealer)
    seating = ", ".join(f"seat {seats[position]} is {position.value}" for position in Position)
    own = f"you are seat {own_seat}" + (f" and hold {_cards_text(dealt.cards)}" if dealt.cards else "")
    return f"deals a new hand: seat {dealt.dealer} is the dealer; {seating}; {own}"


def _declaration_text(declaration: Declaration) -> str:
    parts = ["declares", GAME_TOKENS[declaration.kind].value]
    parts += ["hand"] if declaration.hand else []
    parts += ["ouvert"] if declaration.ouvert else []
    if declaration.announcement is not Announcement.NONE:
        parts.append(ANNOUNCEMENT_TOKENS[declaration.announcement].value)
    return " ".join(parts)


def _result_text(result: ResultView | RamschResultView) -> str:
    if isinstance(result, RamschResultView):
        scores = ", ".join(f"seat {each.seat} {each.score:+d}" for each in result.seats)
        return f"ends the Ramsch, the scores are {scores}"
    outcome = "won" if result.won else "lost"
    declared = GAME_TOKENS[result.declaration.kind].value
    return f"ends the game: seat {result.declarer_seat} {outcome} {declared} for {result.score}"


def _played_text(played: Played) -> str:
    taken = "" if played.trick_taker is None else f" and seat {played.trick_taker} takes the trick"
    return f"plays {_card_text(played.card)}{taken}"


def _text_of(act: Act, own_seat: int) -> str:
    """The act in words: by what it adds to its kind when it adds something, else by its kind alone."""
    match act.detail:
        case Dealt():
            return _deal_text(act.detail, own_seat)
        case int():
            return _VALUE_TEXTS[act.kind].format(act.detail)
        case tuple():
            return f"{_FIXED_TEXTS[act.kind]}: {_cards_text(act.detail)}"
        case Played():
            return _played_text(act.detail)
        case Declaration():
            return _declaration_text(act.detail)
        case Word():
            return f"says {act.detail.value}"
        case ResultView() | RamschResultView():
            return _result_text(act.detail)
        case _:
            return _FIXED_TEXTS[act.kind]


def _entry_of(act: Act, member: MemberActs) -> PlaceEntry:
    """The act as a line of the member's window: written, an act, and its own when the member's seat took it."""
    return PlaceEntry(
        seq=act.seq,
        kind=act.kind.value,
        name=NOBODY_NAME if act.seat is None else f"Seat {act.seat}",
        text=_text_of(act, member.own_seat),
        own=act.seat == member.own_seat,
        act=True,
        traceparent=member.traces.get(act.seq),
    )


def window_of(member: MemberActs) -> PlaceWindow:
    """The window of a table for the member: its acts as lines, the generation being the member's stay."""
    return PlaceWindow(
        generation=member.generation,
        starts_at=member.starts_at,
        entries=tuple(_entry_of(act, member) for act in member.acts),
    )


@dataclass(frozen=True)
class _Standing:
    member: MemberView
    nudges: Mapping[int, NudgeState]
    ask: AskAnswer | None


class MemberStandings:
    """What an agent reads: its standing at the tables and the view of each table it sits at, and nothing for a token
    without agent facts.
    """

    def __init__(
        self, tables: TableService, presence: Presence, asks: AskClock, scheduler: Scheduler, changes: ResourceChanges
    ) -> None:
        self._tables = tables
        self._presence = presence
        self._asks = asks
        self._scheduler = scheduler
        self._changes = changes

    async def current(  # NOSONAR(S7503) MemberResources is async
        self,
        principal: Principal,
    ) -> Collection[str]:
        if token_carries_agent_facts.get() is None:
            return ()
        return _listed(await self._standings(principal))

    async def read(  # NOSONAR(S7503) MemberResources is async
        self, principal: Principal, uri: str
    ) -> MemberStanding | PlaceWindow | PlaceView | None:
        if token_carries_agent_facts.get() is None:
            return None
        if uri == STANDING_URI:
            return MemberStanding(standings=await self._standings(principal))
        window_place = place_ref_from_window_uri(uri)
        if window_place is not None and window_place.kind == TABLE_PLACE_KIND:
            return await self._window(principal, window_place)
        place = place_ref_from_view_uri(uri)
        if place is None or place.kind != TABLE_PLACE_KIND:
            return None
        # Presence belongs to the event loop's thread; only the store read leaves it.
        with self._asks.reading(place.id):
            standing = await self._standing(principal, place.id)
            if standing is None:
                return None
            asks = self._asks_due(principal, uri, place.id, standing.member)
        if standing.ask is None:
            return PlaceView(revision=RESTING_REVISION, awaits_you=False, state={}, traceparent=None)
        return PlaceView(
            revision=revision_of(
                standing.member.view.version, asks + own_nudges(standing.member.view, standing.nudges)
            ),
            awaits_you=True,
            state=standing.ask.model_dump(mode="json", exclude_defaults=True),
            traceparent=standing.member.traceparent,
        )

    async def after_act(self, principal: Principal, tool: str, table_id: str) -> JsonObject:
        """What the answer to `tool`'s act adds to what was done, as the front serves it: the ask the table holds for
        the agent now and what the act told it; nothing for a token without agent facts.
        """
        if token_carries_agent_facts.get() is None:
            return {}
        acts = None
        if tool in ACT_KIND_OF_TOOL:
            acts = await run_in_threadpool(self._tables.member_acts, principal.sub, table_id)
        answer = after_act_answer(tool, acts, await self._standing_ask(principal, table_id))
        return answer.model_dump(mode="json", exclude_defaults=True)

    async def after_refusal(self, principal: Principal, table_id: str) -> JsonObject:
        """What the answer to a refused act adds to its reason: the ask the table still holds for the agent."""
        if token_carries_agent_facts.get() is None:
            return {}
        answer = AfterActAnswer(ask=await self._standing_ask(principal, table_id))
        return answer.model_dump(mode="json", exclude_defaults=True)

    async def _standing_ask(self, principal: Principal, table_id: str) -> AskAnswer | None:
        with self._asks.reading(table_id):
            standing = await self._standing(principal, table_id)
        return None if standing is None else standing.ask

    async def _standing(self, principal: Principal, table_id: str) -> _Standing | None:
        """The member's view, its nudges and the ask the view holds for it now: the one reading both the view and an
        act's answer take, inside the caller's `reading` block."""
        member = await self._member_of(principal, table_id)
        if member is None:
            return None
        nudges = self._asks.nudges_of(member.view)
        return _Standing(member, nudges, ask_answer_of(member.view, nudges))

    async def _member_of(self, principal: Principal, table_id: str) -> MemberView | None:
        return await run_in_threadpool(
            self._tables.member_view, principal.sub, table_id, await self._presence.attendance(table_id)
        )

    async def _window(self, principal: Principal, place: PlaceRef) -> PlaceWindow | None:
        """The window of a table the principal holds a chair at: the acts of the table's latest hand."""
        member = await run_in_threadpool(self._tables.member_acts, principal.sub, place.id)
        return None if member is None else window_of(member)

    def _asks_due(self, principal: Principal, uri: str, table_id: str, member: MemberView) -> int:
        """The asks due for the reader at the version it read, and, on the first read of a version the table waits
        for it at, the pulses for the asks still to come.
        """
        version = member.view.version
        since = self._asks.see(table_id, version)
        if since is None or not member.awaits_you:
            return 0
        if self._asks.claim_pulses(table_id, version, principal.sub):
            self._schedule_pulses(principal, uri, table_id, version, since)
        return asks_due(since, self._asks.now())

    def _schedule_pulses(self, principal: Principal, uri: str, table_id: str, version: int, since: float) -> None:
        now = self._asks.now()
        for ask in range(1, ASKS_AGAIN + 1):
            delay = since + ask * ASK_AGAIN_AFTER - now
            if delay > 0:
                self._scheduler.schedule(delay, partial(self._pulse, principal, uri, table_id, version))

    async def _pulse(
        self, principal: Principal, uri: str, table_id: str, version: int
    ) -> None:  # NOSONAR(S7503) a scheduled action is async
        """Tells the agent its view changed, unless the table has moved on since or no longer waits for the agent:
        what the store holds decides, not what was last read. A failure is logged by its type: the next listen of the
        agent reads today's truth.
        """
        if not self._asks.is_current(table_id, version):
            return
        member = await self._member_of(principal, table_id)
        if member is None or not member.awaits_you or member.view.version != version:
            return
        if not self._asks.is_current(table_id, version):
            return
        try:
            await self._changes.changed(principal, uri)
        except Exception as failure:
            logger.error(SIGNAL_FAILED_EVENT, error_type=type(failure).__name__)

    async def _standings(self, principal: Principal) -> tuple[Standing, ...]:
        present = await readable_present(self._presence)
        # This runs just after the agent's renewal, so an unreadable read counts its lease as running.
        return await run_in_threadpool(
            partial(
                self._tables.standings_of,
                principal.sub,
                serves_view=present is None or principal.sub in present.agents,
                streaming=streaming_in(present),
            )
        )


def accept_invitation_tool(tables: TableService, presence: Presence) -> PersonTool:
    """The accept as a tool of the front: the arguments are the library's, checked by the front before the handler
    runs, not a route's body, and the owner is read from the token's agent facts, never from an argument. The days
    the agent keeps are also bounded by what a chair stores, which the library's check does not know.
    """

    async def handler(request: PersonRequest, arguments: JsonObject) -> ToolOutcome:
        accepted = member_arguments(AcceptInvitationArguments, arguments)
        if accepted.keep_days is not None and accepted.keep_days > MOST_KEEP_DAYS:
            return ToolOutcome(f"{ARGUMENTS_REFUSED_TEXT}: keep_days (less_than_equal)", is_error=True)
        if accepted.place.kind != TABLE_PLACE_KIND:
            return _refused(AcceptInvitationRefusal.STALE_INVITATION)
        table_id = accepted.place.id
        user = resource_person(HTTPConnection(request.scope))
        acceptance = Acceptance(table_id, accepted.invitation, accepted.epoch, accepted.keep_days)
        owner_account = None if user.agent is None else user.agent.owner
        agent = actor_for(user)
        present = await presence.roster()
        result = await run_in_threadpool(
            partial(tables.accept_invitation, agent, owner_account, acceptance, present.at(table_id))
        )
        if result.refusal is not None:
            return _refused(result.refusal)
        presence.wake_table(table_id)
        presence.chair_taken(table_id)
        if result.result_pending:
            await presence.deal_now(table_id)
        standings = await run_in_threadpool(
            partial(tables.standings_of, agent.account_id, serves_view=False, streaming=streaming_in(present))
        )
        state = next((each.state for each in standings if each.place == accepted.place), StandingState.ACTIVE)
        return ToolOutcome(Standing(place=accepted.place, state=state).model_dump_json(), is_error=False)

    return PersonTool(ACCEPT_INVITATION_DECLARATION, handler)


def decline_invitation_tool(tables: TableService) -> PersonTool:
    """The decline as a tool of the front: the arguments are the library's, the agent is the token's, and the core
    decides; a refusal is the stale invitation. The answer is the standing's place as it was declined.
    """

    async def handler(request: PersonRequest, arguments: JsonObject) -> ToolOutcome:
        declined = member_arguments(DeclineInvitationArguments, arguments)
        if declined.place.kind != TABLE_PLACE_KIND:
            return _decline_refused(DeclineInvitationRefusal.STALE_INVITATION)
        agent = actor_for(resource_person(HTTPConnection(request.scope)))
        refusal = await run_in_threadpool(partial(tables.decline_invitation, agent.account_id, declined))
        if refusal is not None:
            return _decline_refused(refusal)
        return ToolOutcome(declined.place.model_dump_json(), is_error=False)

    return PersonTool(DECLINE_INVITATION_DECLARATION, handler)


def set_turn_state_tool(tables: TableService, presence: Presence) -> PersonTool:
    """What the agent states about its turns at a table as a tool of the front: kept for the chair it holds there, or
    refused as `not_held`; the table's streams and the lobby's are woken as after a move, and the version stays.
    """

    async def handler(request: PersonRequest, arguments: JsonObject) -> ToolOutcome:
        stating = member_arguments(SetTurnStateArguments, arguments)
        account_id = resource_person(HTTPConnection(request.scope)).id
        stopped = None if stating.stopped is None else stating.stopped.value
        kept = stating.place.kind == TABLE_PLACE_KIND and await run_in_threadpool(
            tables.set_turn_state, account_id, stating.place.id, stopped, stating.thinking
        )
        if not kept:
            refused = SetTurnStateRefused(refused=SetTurnStateRefusal.NOT_HELD)
            return ToolOutcome(refused.model_dump_json(), is_error=True)
        presence.wake_table(stating.place.id)
        return ToolOutcome("{}", is_error=False)

    return PersonTool(SET_TURN_STATE_DECLARATION, handler)


def _pulse(
    issuer: str, accounts: frozenset[str], change: Callable[[Principal], Coroutine[object, object, None]]
) -> None:
    """Hands each account's `change` to the front's event loop, where `ResourceChanges` lives, from a worker thread.
    The change has committed, so a failure is logged by its type and never turns the command into an error; the
    listener's next listen reads today's truth.
    """
    for account in accounts:
        try:
            anyio.from_thread.run(change, Principal(iss=issuer, sub=account))
        except Exception as failure:
            logger.error(SIGNAL_FAILED_EVENT, error_type=type(failure).__name__)


def _pulse_uri(changes: ResourceChanges, issuer: str, accounts: frozenset[str], uri: str) -> None:
    """Tells each account that `uri` changed."""
    _pulse(issuer, accounts, lambda principal: changes.changed(principal, uri))


def standing_signal(changes: ResourceChanges, issuer: str) -> Callable[[frozenset[str]], None]:
    """The signal `TableService` tells after a commit that changed whether an agent is a member of a table."""

    def tell(accounts: frozenset[str]) -> None:
        _pulse_uri(changes, issuer, accounts, STANDING_URI)

    return tell


def tools_signal(changes: ResourceChanges, issuer: str) -> Callable[[frozenset[str]], None]:
    """The signal `TableService` tells after a commit that changed the tools an agent is offered: it sat down or
    left.
    """

    def tell(accounts: frozenset[str]) -> None:
        _pulse(issuer, accounts, changes.tools_changed)

    return tell


def nudge_signal(changes: ResourceChanges, issuer: str) -> Callable[[str, str], Awaitable[None]]:
    """The signal of a nudge that reached an agent's seat: the agent is told at once on its view's URI. It runs on the
    event loop's thread, where `ResourceChanges` lives, and a failure is logged by its type: the agent's next read
    shows the nudge.
    """

    async def tell(table_id: str, account_id: str) -> None:
        place = PlaceRef(kind=TABLE_PLACE_KIND, id=table_id)
        try:
            await changes.changed(Principal(iss=issuer, sub=account_id), place_view_uri(place))
        except Exception as failure:
            logger.error(SIGNAL_FAILED_EVENT, error_type=type(failure).__name__)

    return tell


def view_signal(changes: ResourceChanges, issuer: str) -> ViewSignal:
    """The signal `TableService` tells after a commit that raised a table's version: each agent seated there is told
    on the window's URI and on the view's, both of which the commit has made readable.
    """

    def tell(table_id: TableId, accounts: frozenset[str]) -> None:
        place = PlaceRef(kind=TABLE_PLACE_KIND, id=table_id.value)
        _pulse_uri(changes, issuer, accounts, place_window_uri(place))
        _pulse_uri(changes, issuer, accounts, place_view_uri(place))

    return tell


@dataclass(frozen=True)
class MemberFront:
    """What the person front serves beside the routes' tools: the accept and the turn state, the standing and the way it
    is signalled."""

    tools: tuple[PersonTool, ...]
    resources: MemberResources
    changes: ResourceChanges
    seated: Callable[[Principal], Awaitable[bool]]
    after_act: Callable[[Principal, str, str], Awaitable[JsonObject]]
    after_refusal: Callable[[Principal, str], Awaitable[JsonObject]]


def member_front(
    tables: TableService, presence: Presence, changes: ResourceChanges, scheduler: Scheduler, asks: AskClock
) -> MemberFront:
    async def seated(principal: Principal) -> bool:
        return await run_in_threadpool(tables.holds_a_chair, principal.sub)

    standings = MemberStandings(tables, presence, asks, scheduler, changes)
    return MemberFront(
        (
            accept_invitation_tool(tables, presence),
            decline_invitation_tool(tables),
            set_turn_state_tool(tables, presence),
        ),
        standings,
        changes,
        seated,
        standings.after_act,
        standings.after_refusal,
    )
