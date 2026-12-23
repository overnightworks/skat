"""Skat's MCP front: the marked routes served as tools at /mcp for the agents of the fleet.

A route becomes a tool only by carrying `agent_tool` as its `openapi_extra`; every other route carries an exclusion
with its reason, and an undecided route stops the build. A tool calls its route in-process through the whole app, so
every middleware and every check of the route applies to it as to a browser; the actor is the account the bearer
gate admitted, never a name the tool's caller gives. A table move's tool answers with what the move did and the ask
that follows it, and not with the table. The tools that are no route are `accept_invitation`,
`decline_invitation` and `set_turn_state`, whose arguments are the agents library's and not a route's body; the
front also serves the agent's standing as a resource, and its skills: the rules of Skat, their on-request detail and
the three on-request groups of the tools a table rarely needs.
"""

import json
import logging
import warnings
from copy import deepcopy
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib.resources import files
from operator import attrgetter
from types import MappingProxyType
from typing import TYPE_CHECKING, Final, cast

from agents.mcp_server import Caller, OfferedTools, PersonTool, PlaceStoreError
from agents.mcp_server.person import McpPersonFront
from agents.mcp_server.route_call import ARGUMENTS_REFUSED_TEXT, route_failed
from agents.mcp_server.routes import route_tools
from agents.mcp_wire import MCP_ENDPOINT_PATH
from agents.member import ACCEPT_INVITATION_TOOL, DECLINE_INVITATION_TOOL, SET_TURN_STATE_TOOL
from agents.skills import SkillFile, load_skill
from agents.tools import Principal, ToolEffect, ToolOutcome, agent_tool, not_an_agent_tool
from logline import StepTimer, set_route
from pydantic import BaseModel, JsonValue, ValidationError
from starlette.requests import HTTPConnection
from starlette.routing import Route
from webauth.middleware.bearer_gate import (
    BearerGate,
    MarkedRoute,
    ProtectedResource,
    resource_person,
)
from webauth.policies import AuthorizedParties
from webauth.ports import StoreUnavailableError

from skat.engine.kontra import Word
from skat.table.records import PlanMode

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Collection, Iterable, Mapping

    from agents.mcp_server import AdmittedCall, PersonRequest
    from agents.tools import JsonObject
    from fastapi import FastAPI
    from starlette.types import Scope
    from webauth.ports import AgentFacts

    from skat.web.member_place import MemberFront
    from skat.web.settings import RealmSettings

_LOGGER = logging.getLogger(__name__)

READ_TABLE_TOOL: Final = "read_table"
READ_SERIES_LIST_TOOL: Final = "read_series_list"
READ_PAUSED_TABLES_TOOL: Final = "read_paused_tables"
PLAY_CARD_TOOL: Final = "play_card"
# The `auction_` prefix keeps the forehand's "Spielen" apart from `play_card`.
AUCTION_BID_TOOL: Final = "auction_bid"
AUCTION_HOLD_TOOL: Final = "auction_hold"
AUCTION_PASS_TOOL: Final = "auction_pass"  # noqa: S105 - the word for dropping out of the auction and no password
AUCTION_PLAY_TOOL: Final = "auction_play"
AUCTION_PLAN_TOOL: Final = "auction_plan"
GIVE_UP_GAME_TOOL: Final = "give_up_game"
SHORTEN_GAME_TOOL: Final = "shorten_game"
PLAY_OPEN_TOOL: Final = "play_open"
THROW_DOWN_CARDS_TOOL: Final = "throw_down_cards"
AGREE_TO_GIVE_UP_TOOL: Final = "agree_to_give_up"
DECLINE_GIVE_UP_TOOL: Final = "decline_give_up"
CONTINUE_AFTER_RESULT_TOOL: Final = "continue_after_result"
CONTINUE_AFTER_EVERY_RESULT_TOOL: Final = "continue_after_every_result"
AGREE_TO_END_SERIES_TOOL: Final = "agree_to_end_series"
REFUSE_TO_END_SERIES_TOOL: Final = "refuse_to_end_series"
START_NEW_SERIES_TOOL: Final = "start_new_series"
CHANGE_NEXT_SERIES_SETTINGS_TOOL: Final = "change_next_series_settings"
STOP_PLAYING_TOOL: Final = "stop_playing"
AGREE_TO_ABORT_HAND_TOOL: Final = "agree_to_abort_hand"
REFUSE_TO_ABORT_HAND_TOOL: Final = "refuse_to_abort_hand"
TAKE_SKAT_TOOL: Final = "take_skat"
PUT_BACK_CARDS_TOOL: Final = "put_back_cards"
DECLARE_GAME_TOOL: Final = "declare_game"
RAMSCH_TAKE_SKAT_TOOL: Final = "ramsch_take_skat"
RAMSCH_PUT_BACK_CARDS_TOOL: Final = "ramsch_put_back_cards"
RAMSCH_PUSH_SKAT_TOOL: Final = "ramsch_push_skat"
RAMSCH_DECLARE_GRAND_HAND_TOOL: Final = "ramsch_declare_grand_hand"
SAY_KONTRA_TOOL: Final = "say_kontra"
SAY_NO_WORD_TOOL: Final = "say_no_word"
OPEN_TABLE_TOOL: Final = "open_table"
SIT_DOWN_TOOL: Final = "sit_down"
STAND_UP_TOOL: Final = "stand_up"
READ_RULE_SETS_TOOL: Final = "read_rule_sets"
SAVE_RULE_SET_TOOL: Final = "save_rule_set"
NUDGE_SEAT_TOOL: Final = "nudge_seat"
THROW_REACTION_TOOL: Final = "throw_reaction"


class Exclusion(StrEnum):
    """Why a route is no tool; one wording per class, read by whoever reviews what an agent reaches."""

    BROWSER_PAGE = "a page or a redirect that only the browser uses"
    READINESS_PROBE = "the edge's readiness probe, no action of an agent"
    LIVENESS_PROBE = "the edge's liveness probe, no action of an agent"
    ACCOUNT_NAME = "the page's name for its person; an agent's name is in its token"
    LIVE_STREAM = "a stream the page keeps open; an agent's live view is a resource, not a tool"
    CALL_FRAME = "what the framed page tells its call; an agent sits in no frame"
    FINAL_DELETION = "a final deletion is not yet a tool"
    PERSON_ACT = "calling an agent is a person's act, no agent's tool"
    PERSON_SWITCH = "the page's switch turns a standing word off; an agent keeps its word until it stands up"
    TABLE_LOOK = "a table's look is for the people who sit at it; an agent plays without seeing it"
    GAME_SHEET = "the page's sheet of one finished game; an agent reads the list of the games"
    DEVICE_SUBSCRIPTION = "a person's browser asks to be rung; an agent has no browser"


def excluded(reason: Exclusion) -> dict[str, object]:
    """The route's `openapi_extra` when it is no tool."""
    return not_an_agent_tool(reason=reason.value)


READ_TABLE_MARK: Final = agent_tool(name=READ_TABLE_TOOL, effect=ToolEffect.READ_ONLY)
READ_SERIES_LIST_MARK: Final = agent_tool(name=READ_SERIES_LIST_TOOL, effect=ToolEffect.READ_ONLY)
READ_PAUSED_TABLES_MARK: Final = agent_tool(name=READ_PAUSED_TABLES_TOOL, effect=ToolEffect.READ_ONLY)
PLAY_CARD_MARK: Final = agent_tool(name=PLAY_CARD_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AUCTION_BID_MARK: Final = agent_tool(name=AUCTION_BID_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AUCTION_HOLD_MARK: Final = agent_tool(name=AUCTION_HOLD_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AUCTION_PASS_MARK: Final = agent_tool(name=AUCTION_PASS_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AUCTION_PLAY_MARK: Final = agent_tool(name=AUCTION_PLAY_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AUCTION_PLAN_MARK: Final = agent_tool(name=AUCTION_PLAN_TOOL, effect=ToolEffect.SIDE_EFFECTING)
GIVE_UP_GAME_MARK: Final = agent_tool(name=GIVE_UP_GAME_TOOL, effect=ToolEffect.SIDE_EFFECTING)
SHORTEN_GAME_MARK: Final = agent_tool(name=SHORTEN_GAME_TOOL, effect=ToolEffect.SIDE_EFFECTING)
PLAY_OPEN_MARK: Final = agent_tool(name=PLAY_OPEN_TOOL, effect=ToolEffect.SIDE_EFFECTING)
THROW_DOWN_CARDS_MARK: Final = agent_tool(name=THROW_DOWN_CARDS_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AGREE_TO_GIVE_UP_MARK: Final = agent_tool(name=AGREE_TO_GIVE_UP_TOOL, effect=ToolEffect.SIDE_EFFECTING)
DECLINE_GIVE_UP_MARK: Final = agent_tool(name=DECLINE_GIVE_UP_TOOL, effect=ToolEffect.SIDE_EFFECTING)
CONTINUE_AFTER_RESULT_MARK: Final = agent_tool(name=CONTINUE_AFTER_RESULT_TOOL, effect=ToolEffect.SIDE_EFFECTING)
CONTINUE_AFTER_EVERY_RESULT_MARK: Final = agent_tool(
    name=CONTINUE_AFTER_EVERY_RESULT_TOOL, effect=ToolEffect.SIDE_EFFECTING
)
AGREE_TO_END_SERIES_MARK: Final = agent_tool(name=AGREE_TO_END_SERIES_TOOL, effect=ToolEffect.SIDE_EFFECTING)
REFUSE_TO_END_SERIES_MARK: Final = agent_tool(name=REFUSE_TO_END_SERIES_TOOL, effect=ToolEffect.SIDE_EFFECTING)
START_NEW_SERIES_MARK: Final = agent_tool(name=START_NEW_SERIES_TOOL, effect=ToolEffect.SIDE_EFFECTING)
CHANGE_NEXT_SERIES_SETTINGS_MARK: Final = agent_tool(
    name=CHANGE_NEXT_SERIES_SETTINGS_TOOL, effect=ToolEffect.SIDE_EFFECTING
)
STOP_PLAYING_MARK: Final = agent_tool(name=STOP_PLAYING_TOOL, effect=ToolEffect.SIDE_EFFECTING)
AGREE_TO_ABORT_HAND_MARK: Final = agent_tool(name=AGREE_TO_ABORT_HAND_TOOL, effect=ToolEffect.SIDE_EFFECTING)
REFUSE_TO_ABORT_HAND_MARK: Final = agent_tool(name=REFUSE_TO_ABORT_HAND_TOOL, effect=ToolEffect.SIDE_EFFECTING)
TAKE_SKAT_MARK: Final = agent_tool(name=TAKE_SKAT_TOOL, effect=ToolEffect.SIDE_EFFECTING)
PUT_BACK_CARDS_MARK: Final = agent_tool(name=PUT_BACK_CARDS_TOOL, effect=ToolEffect.SIDE_EFFECTING)
DECLARE_GAME_MARK: Final = agent_tool(name=DECLARE_GAME_TOOL, effect=ToolEffect.SIDE_EFFECTING)
RAMSCH_TAKE_SKAT_MARK: Final = agent_tool(name=RAMSCH_TAKE_SKAT_TOOL, effect=ToolEffect.SIDE_EFFECTING)
RAMSCH_PUT_BACK_CARDS_MARK: Final = agent_tool(name=RAMSCH_PUT_BACK_CARDS_TOOL, effect=ToolEffect.SIDE_EFFECTING)
RAMSCH_PUSH_SKAT_MARK: Final = agent_tool(name=RAMSCH_PUSH_SKAT_TOOL, effect=ToolEffect.SIDE_EFFECTING)
RAMSCH_DECLARE_GRAND_HAND_MARK: Final = agent_tool(
    name=RAMSCH_DECLARE_GRAND_HAND_TOOL, effect=ToolEffect.SIDE_EFFECTING
)
SAY_KONTRA_MARK: Final = agent_tool(name=SAY_KONTRA_TOOL, effect=ToolEffect.SIDE_EFFECTING)
SAY_NO_WORD_MARK: Final = agent_tool(name=SAY_NO_WORD_TOOL, effect=ToolEffect.SIDE_EFFECTING)
OPEN_TABLE_MARK: Final = agent_tool(name=OPEN_TABLE_TOOL, effect=ToolEffect.SIDE_EFFECTING)
SIT_DOWN_MARK: Final = agent_tool(name=SIT_DOWN_TOOL, effect=ToolEffect.SIDE_EFFECTING)
STAND_UP_MARK: Final = agent_tool(name=STAND_UP_TOOL, effect=ToolEffect.SIDE_EFFECTING)
READ_RULE_SETS_MARK: Final = agent_tool(name=READ_RULE_SETS_TOOL, effect=ToolEffect.READ_ONLY)
SAVE_RULE_SET_MARK: Final = agent_tool(name=SAVE_RULE_SET_TOOL, effect=ToolEffect.SIDE_EFFECTING)
NUDGE_SEAT_MARK: Final = agent_tool(name=NUDGE_SEAT_TOOL, effect=ToolEffect.SIDE_EFFECTING)
THROW_REACTION_MARK: Final = agent_tool(name=THROW_REACTION_TOOL, effect=ToolEffect.SIDE_EFFECTING)


# The tools of a table's moves, whose route answers with the whole table; an agent is told only what the move did and
# the ask that follows it, and reads the table through READ_TABLE_TOOL or its live resource. A page's route answers
# unchanged. Taking or leaving a chair is no move: its answer names who held the chair and which one the agent may
# return to.
TABLE_COMMAND_TOOLS: Final = frozenset(
    {
        PLAY_CARD_TOOL,
        AUCTION_BID_TOOL,
        AUCTION_HOLD_TOOL,
        AUCTION_PASS_TOOL,
        AUCTION_PLAY_TOOL,
        AUCTION_PLAN_TOOL,
        GIVE_UP_GAME_TOOL,
        SHORTEN_GAME_TOOL,
        PLAY_OPEN_TOOL,
        THROW_DOWN_CARDS_TOOL,
        AGREE_TO_GIVE_UP_TOOL,
        DECLINE_GIVE_UP_TOOL,
        CONTINUE_AFTER_RESULT_TOOL,
        CONTINUE_AFTER_EVERY_RESULT_TOOL,
        AGREE_TO_END_SERIES_TOOL,
        REFUSE_TO_END_SERIES_TOOL,
        START_NEW_SERIES_TOOL,
        CHANGE_NEXT_SERIES_SETTINGS_TOOL,
        STOP_PLAYING_TOOL,
        AGREE_TO_ABORT_HAND_TOOL,
        REFUSE_TO_ABORT_HAND_TOOL,
        TAKE_SKAT_TOOL,
        PUT_BACK_CARDS_TOOL,
        DECLARE_GAME_TOOL,
        RAMSCH_TAKE_SKAT_TOOL,
        RAMSCH_PUT_BACK_CARDS_TOOL,
        RAMSCH_PUSH_SKAT_TOOL,
        RAMSCH_DECLARE_GRAND_HAND_TOOL,
        SAY_KONTRA_TOOL,
        SAY_NO_WORD_TOOL,
        NUDGE_SEAT_TOOL,
    }
)


# Every agent is offered the reads, so it finds out what it needs whatever it is doing. An account that holds no chair
# is offered the lobby tools; the turn state is among them, so an agent that holds no chair gets the tool's own refusal
# and not a not-offered text. A seated agent is offered one fixed set, the tools of every moment of a table, which does
# not change with the moment: the list stays the same through a game, and a route refuses a tool the table's rules do
# not allow now. The offer is a display filter and no right.
_READ_TOOLS: Final = frozenset({READ_TABLE_TOOL, READ_SERIES_LIST_TOOL, READ_PAUSED_TABLES_TOOL, READ_RULE_SETS_TOOL})
LOBBY_TOOLS: Final = _READ_TOOLS | {
    ACCEPT_INVITATION_TOOL,
    DECLINE_INVITATION_TOOL,
    SET_TURN_STATE_TOOL,
    OPEN_TABLE_TOOL,
    SIT_DOWN_TOOL,
    SAVE_RULE_SET_TOOL,
}
SEATED_TOOLS: Final = (
    _READ_TOOLS
    | TABLE_COMMAND_TOOLS
    | {STAND_UP_TOOL, THROW_REACTION_TOOL, ACCEPT_INVITATION_TOOL, DECLINE_INVITATION_TOOL, SET_TURN_STATE_TOOL}
)


@cache
def table_skills() -> Mapping[str, SkillFile]:
    """The skills the front serves by name: the packaged directories of `skills`, each a single `SKILL.md` named for
    its skill. A skill that names tools in `metadata.tools` is a group of them, loaded on request; the core is every
    seated tool no skill names.
    """
    directories = sorted((files("skat.web") / "skills").iterdir(), key=attrgetter("name"))
    return MappingProxyType({each.name: load_skill(each) for each in directories if each.is_dir()})


def skills_naming(tools: Iterable[str]) -> list[str]:
    """The names of the skills whose tools include any of `tools`, in the order the front lists them."""
    wanted = set(tools)
    return [name for name, skill in table_skills().items() if wanted.intersection(skill.entry.tools)]


type IsSeated = Callable[[Principal], Awaitable[bool]]


class CommandDoneAnswer(BaseModel):
    """What a table command did for an agent: the tool, and the table's version after it.

    The version is the one the agent's next command names; the turn message names the table.
    """

    done: str
    version: int


def _compact(answer: JsonValue) -> str:
    return json.dumps(answer, separators=(",", ":"), ensure_ascii=False)


def _is_empty(value: JsonValue) -> bool:
    """Whether `value` is null, false or an empty string, list or object; a number is never empty, a score of 0 says
    something.
    """
    return value is None or value is False or (isinstance(value, str | list | dict) and not value)


def _without_empty(answer: JsonValue) -> JsonValue:
    if isinstance(answer, list):
        return [_without_empty(each) for each in answer]
    if isinstance(answer, dict):
        return _without_empty_members(answer)
    return answer


def _without_empty_members(answer: JsonObject) -> JsonObject:
    """`answer` without the members that are null, false or empty, pruned from the inside out so an object that empties
    goes too. A list keeps every element, so each stays at its position.
    """
    pruned = {key: _without_empty(member) for key, member in answer.items()}
    return {key: member for key, member in pruned.items() if not _is_empty(member)}


def _with(content: str, told: JsonObject) -> str:
    """The answer's JSON object `content` with the fields of `told` added after its own."""
    return _compact({**json.loads(content), **told})


class CallNotRun(StrEnum):
    """Why a table move's tool call failed before it became a table command."""

    INVALID_ARGUMENTS = "invalid-arguments"
    ROUTE_REFUSED = "route-refused"
    ROUTE_FAILED = "route-failed"


class _InvalidFields(BaseModel):
    """The route's answer to a body that did not validate: a list of the fields at fault."""

    detail: list[object]


def _not_run_reason(outcome: ToolOutcome) -> CallNotRun:
    """Why the call failed with no refusal named: the arguments the front could not map to the route, the fields the
    route found invalid, another refusal of the route, such as an unknown table, or the route's own failure, as the
    library decides it.
    """
    if outcome.content == ARGUMENTS_REFUSED_TEXT:
        return CallNotRun.INVALID_ARGUMENTS
    if route_failed(outcome):
        return CallNotRun.ROUTE_FAILED
    try:
        _InvalidFields.model_validate_json(outcome.content)
    except ValidationError:
        return CallNotRun.ROUTE_REFUSED
    return CallNotRun.INVALID_ARGUMENTS


def _is_refusal(outcome: ToolOutcome) -> bool:
    """Whether the failed `outcome` is a route's refusal, a JSON object that names its `reason`."""
    try:
        refusal = json.loads(outcome.content)
    except json.JSONDecodeError:
        return False
    return isinstance(refusal, dict) and "reason" in refusal


def _done_answering(tool: PersonTool, member: MemberFront) -> PersonTool:
    """The tool, with a table move's success answered as `CommandDoneAnswer` and a refusal by its reason, each with
    what the member front adds to it: the ask the table holds for the agent after the move; a failure passes as given.
    """
    name = tool.declaration.name
    if name not in TABLE_COMMAND_TOOLS:
        return tool

    async def handler(request: PersonRequest, arguments: JsonObject) -> ToolOutcome:
        outcome = await tool.handler(request, arguments)
        if outcome.is_error:
            if not _is_refusal(outcome):
                step = StepTimer("tool_not_run.ended", _LOGGER, tool_name=name)
                reason = _not_run_reason(outcome)
                if reason is CallNotRun.ROUTE_FAILED:
                    step.fail(reason)
                else:
                    step.refuse(reason)
                step.end()
                return outcome
            told = await member.after_refusal(request.caller, str(arguments["table_id"]))
            return ToolOutcome(_with(outcome.content, told), is_error=True)
        table = json.loads(outcome.content)
        done = CommandDoneAnswer(done=name, version=table["version"])
        told = await member.after_act(request.caller, name, table["id"])
        return ToolOutcome(_with(done.model_dump_json(), told), is_error=False)

    return PersonTool(tool.declaration, handler)


_LEFT_OUT_SENTENCE: Final = "A field it leaves out is null, false or empty."


def _answering_without_empty(tool: PersonTool) -> PersonTool:
    """The tool, with a refusal, and the table read's answer, told without their null, false and empty members; the
    description of the read says so once.
    """
    declaration = tool.declaration
    reads_table = declaration.name == READ_TABLE_TOOL
    if reads_table:
        declaration = declaration.model_copy(update={"description": f"{declaration.description} {_LEFT_OUT_SENTENCE}"})

    async def handler(request: PersonRequest, arguments: JsonObject) -> ToolOutcome:
        outcome = await tool.handler(request, arguments)
        shortened = _is_refusal(outcome) if outcome.is_error else reads_table
        if not shortened:
            return outcome
        content = _compact(_without_empty_members(json.loads(outcome.content)))
        return ToolOutcome(content, is_error=outcome.is_error)

    return PersonTool(declaration, handler)


def offered_tools_by(is_seated: IsSeated, every_tool: frozenset[str]) -> OfferedTools:
    """What `tools/list` and `tools/call` offer the admitted call's token: every tool for a token that is no agent's,
    else the seated tools when its account holds a chair and the lobby tools when it holds none.
    """

    async def offered(caller: Caller) -> Collection[str]:
        if not caller.agent_account:
            return every_tool
        return SEATED_TOOLS if await is_seated(caller.principal) else LOBBY_TOOLS

    return offered


# These domain types document themselves for the code that reads them; a tool's schema carries a type's description
# with every request field of it, and the ask already names the choice, so the shown tools leave it out.
_TYPES_DESCRIBED_ONLY_IN_CODE: Final = (Word, PlanMode)


def _document_for_tools(document: JsonObject) -> JsonObject:
    """A copy of the route document whose tool schemas carry no description of the domain types that name it."""
    shaped = deepcopy(document)
    schemas = cast("JsonObject", cast("JsonObject", shaped["components"])["schemas"])
    for each in _TYPES_DESCRIBED_ONLY_IN_CODE:
        cast("JsonObject", schemas[each.__name__]).pop("description")
    return shaped


@dataclass(frozen=True)
class McpAccess:
    """What the host installs for /mcp: the front its lifespan runs, and the gate that admits it."""

    front: McpPersonFront
    bearer_gate: BearerGate


def _hearing_agent(
    agent_heard: Callable[[str, AgentFacts], Awaitable[None]],
) -> AdmittedCall:
    """What the front awaits for every admitted call: an agent's facts go to `agent_heard`."""

    async def hear_agent(caller: Caller, scope: Scope) -> None:
        """Tells the host of an agent whose call was admitted what its token carries; a person's token is heard by
        nobody.
        """
        facts = resource_person(HTTPConnection(scope)).agent
        if facts is None:
            return
        try:
            await agent_heard(caller.principal.sub, facts)
        except PlaceStoreError as failure:
            raise StoreUnavailableError("the store of agents' leases cannot be reached") from failure

    return hear_agent


def mount_mcp(
    app: FastAPI,
    issuer: str,
    public_origin: str,
    agent_heard: Callable[[str, AgentFacts], Awaitable[None]],
    member: MemberFront,
    realm: RealmSettings,
) -> McpAccess:
    """Serve /mcp and return the gate that admits it, for `WebAuth.install`, which serves the resource's metadata
    document; call it after the last route of the schema is registered.

    The front serves only inside `running()`, which the host's lifespan enters. `agent_heard(account_id, facts)` is
    awaited once per request the front dispatches, for every admitted call of an agent, with the facts of its token; a
    store that cannot keep the renewal is webauth's outage, answered with its 503 and `Retry-After`. Beside the
    routes' tools the front serves the member's accept tool, its standing as a resource and the changes that signal
    it; an agent is offered the lobby or the seated tools.
    """
    with warnings.catch_warnings():
        # A route for GET and HEAD gives both operations one id, which the tool generator never reads.
        warnings.filterwarnings("ignore", message="Duplicate Operation ID", category=UserWarning)
        document = app.openapi()
    tools = route_tools(_document_for_tools(document), app, mark_route=MarkedRoute)
    resource = ProtectedResource(
        url=f"{public_origin}{MCP_ENDPOINT_PATH}",
        scope=realm.mcp_scope,
        required_group=realm.mcp_group,
        agent_group=realm.agent_group,
        authorized_parties=AuthorizedParties(frozenset({realm.mcp_client_id})),
        marked_routes=tools.marks,
    )

    def resolve_person(scope: Scope) -> Caller:
        set_route(scope, MCP_ENDPOINT_PATH)
        person = resource_person(HTTPConnection(scope))
        return Caller(Principal(iss=issuer, sub=person.id), agent_account=person.agent is not None)

    served_tools = (*(_done_answering(_answering_without_empty(each), member) for each in tools.tools), *member.tools)
    front = McpPersonFront(
        served_tools,
        resolve_person=resolve_person,
        resources=member.resources,
        changes=member.changes,
        offered_tools=offered_tools_by(member.seated, frozenset(each.declaration.name for each in served_tools)),
        skills=tuple(table_skills().values()),
        admitted=_hearing_agent(agent_heard),
    )
    # No methods named, so every method reaches the front, which refuses all but POST itself.
    app.router.routes.append(Route(MCP_ENDPOINT_PATH, endpoint=front))
    return McpAccess(front, BearerGate(resource=resource))
