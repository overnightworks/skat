import asyncio
import signal
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING, Final, NoReturn, cast

import anyio.from_thread
import structlog
from agents.mcp_server.listen import ResourceChanges
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from logline import StepTimer, current_traceparent
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from webauth.config import installed_web_auth_config
from webauth.policies import (
    CspDirective,
    PathRules,
    RateLimitPolicy,
    SecurityHeadersPolicy,
    default_content_security_policy,
)
from webauth.session_groups import SessionGroups

from skat.table.records import TableId
from skat.table.sharing import Sharing
from skat.web.abort import create_abort_router
from skat.web.account import create_account_router, issuer_account_page
from skat.web.auction import create_auction_router
from skat.web.call import create_call_router
from skat.web.calling import AgentRoster, CallerGroups, create_calling_router
from skat.web.constants import PROBE_PATHS, STREAM_HEARTBEAT_SECONDS
from skat.web.declaring import create_declaring_router
from skat.web.end_answers import EndAnswers
from skat.web.game_list import create_game_list_router
from skat.web.gate import session_gate
from skat.web.kontra import create_kontra_router
from skat.web.lobby import AttentionSource, create_lobby_router
from skat.web.look_manifests import LookManifests, read_look_manifests
from skat.web.mcp import McpAccess, mount_mcp
from skat.web.member_place import member_front, standing_signal, tools_signal, view_changed_signal, view_signal
from skat.web.nudging import create_nudging_router
from skat.web.paused import create_paused_router
from skat.web.playing import create_playing_router
from skat.web.presence import Presence, StandingSignal
from skat.web.presence_commands import AgentLeases, AskPulse, ChairHold, EmptyTable, NextDeal
from skat.web.presence_scheduler import LoopScheduler, Scheduler
from skat.web.presence_timers import PRODUCTION_TIMERS, PresenceTimers
from skat.web.pushing import create_pushing_router
from skat.web.reacting import create_reacting_router
from skat.web.ready import create_ready_router
from skat.web.routes import BuiltPages, create_router, load_built_pages, unknown_address_handler
from skat.web.rule_sets import create_rule_sets_router
from skat.web.run_line import RUN_LOGGER, RunLine
from skat.web.seating import create_seating_router
from skat.web.series_end import create_series_end_router
from skat.web.sign_in import (
    ISSUER_OVER_HTTPS,
    SignInConfigs,
    SignInPorts,
    build_sign_in_configs,
    build_web_auth,
    create_pages_router,
    install_web_auth,
)
from skat.web.stopping import create_stopping_router
from skat.web.streams import StreamSlots, StreamSource, create_streams_router
from skat.web.style import create_style_router
from skat.web.tables import create_tables_router
from skat.web.wakes import SharedWakes, WakeList
from skat.web.web_push import create_web_push_router

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
    from contextlib import AbstractAsyncContextManager, AbstractContextManager
    from pathlib import Path

    from agents.mcp_server import AgentPlaceStore, MemberLeases, PlaceStore
    from agents.sharing import SharingList
    from webauth.oidc import OidcRelyingParty
    from webauth.ports import PersonHoldings, RateLimitBackend, SessionTransaction, WallClock
    from webauth.web_auth import IssuerCalls, WebAuth

    from skat.store.person_erasure import Departed
    from skat.table.reacting import ReactionLog
    from skat.table.rule_sets import RuleSetService
    from skat.table.rules import Attendance
    from skat.table.server_steps import EndAnswerLapse, ServerSteps
    from skat.table.service import TableService
    from skat.web.calling import HeldAnswers
    from skat.web.presence_roster import StreamLeases
    from skat.web.settings import ServerSettings
    from skat.web.wakes import WakeChannel
    from skat.web.web_push import WebPushSubscriptions
    from skat.web_push.sender import WebPushSender


UNPLAYED_SWEEP_SECONDS: Final = 3600
# How often a pod re-reads the stored proposals to end a series, so one whose timer ran on a pod that is gone lapses.
END_ANSWER_RECOVERY_SECONDS: Final = 15


@dataclass(frozen=True, kw_only=True)
class ServerRounds:
    """How often the server runs its two standing rounds: the end of unplayed tables and the re-read of the stored end
    proposals.
    """

    unplayed_sweep_seconds: float = UNPLAYED_SWEEP_SECONDS
    end_answer_recovery_seconds: float = END_ANSWER_RECOVERY_SECONDS


STANDARD_ROUNDS: Final = ServerRounds()


@dataclass(frozen=True, kw_only=True)
class Clocks:
    """The two clocks the server reads: the wall clock that judges when a session expires, and the clock of the chair
    holds and of the waits at the table, which a test that lets a minute pass moves itself. `chair_scheduler` runs the
    timers of those holds and waits; without one each app runs them on its own event loop.
    """

    wall: WallClock = time.time
    chair: Callable[[], float] = time.monotonic
    chair_scheduler: Scheduler | None = None


STANDARD_CLOCKS: Final = Clocks()


log = structlog.get_logger()


async def _always_ready() -> bool:  # NOSONAR(S7503) the database_ready port is awaited
    return True


def end_with_sigterm() -> None:
    """Ask the server to stop as an orchestrator does, which ends its streams and lets the platform restart it."""
    signal.raise_signal(signal.SIGTERM)


def _agent_changes(store: PlaceStore) -> ResourceChanges:
    """The changes the pods tell their listening agents through `store`."""
    return ResourceChanges(store)


@dataclass(frozen=True, kw_only=True)
class WebPush:
    """What the web push routes work with: the store of the browsers' subscriptions and the sender that rings them."""

    subscriptions: WebPushSubscriptions
    sender: WebPushSender


@dataclass(frozen=True, kw_only=True)
class PodLinks:
    """What the pods of one deployment share: the counts of their sign-in limits, the channel that carries their
    wakes, the place store that tells them which agents listen and what changed for them and keeps each agent's lease
    with its name and owner, the leases that count who watches which table, the reactions thrown at tables, the held
    groups of who may call agents, how a pod stops itself when the wake channel cannot be heard, and the timers of
    the presence they all run. `resource_changes` makes the changes the pods tell their agents over the place store.
    `sharing_list` reads the list of who said yes to agents, as the pod holds it now (None while it has no valid
    list); no source means the app has not adopted the admission.
    """

    rate_limits: RateLimitBackend
    wake_channel: WakeChannel
    place_store: AgentPlaceStore
    stream_leases: StreamLeases
    reactions: ReactionLog
    held_answers: HeldAnswers
    end_process: Callable[[], None] = end_with_sigterm
    sharing_list: Callable[[], SharingList | None] | None = None
    timers: PresenceTimers = PRODUCTION_TIMERS
    resource_changes: Callable[[PlaceStore], ResourceChanges] = _agent_changes


def _content_security_policy(pages: BuiltPages, call_origin: str | None) -> str:
    added_sources: dict[CspDirective, Sequence[str]] = {CspDirective.STYLE_SRC: pages.shell.style_sources}
    if call_origin is not None:
        added_sources[CspDirective.FRAME_ANCESTORS] = (call_origin,)
    return default_content_security_policy(pages.script_hashes, added_sources=added_sources)


def _build_web_auth(
    sign_in_configs: SignInConfigs,
    issuer_calls: IssuerCalls,
    stores: SignInPorts,
    pages: BuiltPages,
    call_origin: str | None,
) -> WebAuth:
    return build_web_auth(
        sign_in_configs,
        issuer_calls,
        stores,
        pages.sign_in,
        security_headers=SecurityHeadersPolicy(content_security_policy=_content_security_policy(pages, call_origin)),
        # The probe paths are the edge probes, readiness and liveness.
        rate_limit=RateLimitPolicy(exempt=PathRules(exact=PROBE_PATHS)),
        gate=session_gate(pages.public_rules),
    )


def _chair_hold(
    settings: ServerSettings, steps: ServerSteps, clock: Callable[[], float], scheduler: Scheduler
) -> ChairHold:
    async def leave(table_id: str, account_id: str) -> None:
        await run_in_threadpool(
            steps.note_leave, TableId(table_id), account_id, settings.chair_hold_seconds, newest_wins=True
        )

    async def lapse(table_id: str, account_id: str) -> None:
        await run_in_threadpool(
            steps.note_leave, TableId(table_id), account_id, settings.chair_hold_seconds, newest_wins=False
        )

    async def clear(table_id: str, account_id: str) -> None:
        await run_in_threadpool(steps.clear_hold, TableId(table_id), account_id)

    async def due() -> list[tuple[str, str]]:
        return [(held.table_id.value, held.account_id) for held in await run_in_threadpool(steps.due_holds)]

    async def free_chair(table_id: str, account_id: str, absent: AbstractContextManager[bool | None]) -> bool:
        return await run_in_threadpool(steps.free_held_chair, TableId(table_id), account_id, absent)

    return ChairHold(clock, scheduler, leave, lapse, clear, due, free_chair)


def _agent_leases(tables: TableService, place_store: AgentPlaceStore, issuer: str) -> AgentLeases:
    async def seated_tables(account_id: str) -> list[str]:
        held = await run_in_threadpool(tables.tables_held_by, account_id)
        return [table_id.value for table_id in held]

    return AgentLeases(place_store, issuer, seated_tables)


def _caller_groups(
    relying_party: OidcRelyingParty,
    sign_in_configs: SignInConfigs,
    stores: SignInPorts,
    held_answers: HeldAnswers,
) -> CallerGroups:
    groups = SessionGroups(relying_party, stores.session_transaction, sign_in_configs.web_auth)
    return CallerGroups(groups, sign_in_configs.web_auth, held_answers)


def _agent_roster(
    changes: ResourceChanges,
    relying_party: OidcRelyingParty,
    leases: MemberLeases,
    sign_in_configs: SignInConfigs,
) -> AgentRoster:
    return AgentRoster(changes.listeners, relying_party.issuer, leases, sign_in_configs.web_auth.signing_key)


def _telling_agents(tables: TableService, changes: ResourceChanges, issuer: str) -> TableService:
    """`tables` storing the trace of each commit and telling agents their standing, their tables' views and their
    tools.
    """
    return (
        tables.with_trace(current_traceparent)
        .with_standing_signal(standing_signal(changes, issuer))
        .with_view_signal(view_signal(changes, issuer))
        .with_tools_signal(tools_signal(changes, issuer))
    )


def _admitting(
    tables: TableService, sharing_list: Callable[[], SharingList | None] | None, issuer: str
) -> TableService:
    """`tables` where an agent and a person not known yes to agents never share a table, once the host holds the list
    source; without one the app has not adopted the admission.
    """
    return tables if sharing_list is None else tables.with_sharing(Sharing(sharing_list, issuer))


def _wake_left(presence: Presence, departed: Departed) -> None:
    for table_id in departed.changed_tables:
        presence.wake_table(table_id)
    for _, after in departed.saved:
        presence.chair_freed(after.id.value)


def _tell_left(tables: TableService, presence: Presence, departed: Departed) -> None:
    """Tell what a committed erasure left: the agents at once, and the open pages and the presence on the event loop,
    from the worker thread the erasure runs on.
    """
    tables.tell_left(departed.saved, departed.called_off)
    anyio.from_thread.run_sync(_wake_left, presence, departed)


def _next_deal(steps: ServerSteps) -> NextDeal:
    async def deal(table_id: str, attendance: AbstractContextManager[Attendance | None]) -> bool:
        return await run_in_threadpool(steps.deal_next, TableId(table_id), attendance)

    async def after_pause(
        table_id: str, attendance: Callable[[frozenset[str]], AbstractContextManager[Attendance | None]]
    ) -> bool:
        return await run_in_threadpool(steps.deal_after_pause, TableId(table_id), attendance)

    async def pause(table_id: str) -> None:
        await run_in_threadpool(steps.pause_next_deal, TableId(table_id))

    async def defer(table_id: str) -> None:
        await run_in_threadpool(steps.deal_next_soon, TableId(table_id))

    async def due() -> list[str]:
        return [table_id.value for table_id in await run_in_threadpool(steps.due_next_deals)]

    return NextDeal(deal, after_pause, pause, defer, due)


def _ask_pulse(steps: ServerSteps, tell: Callable[[str, str], Awaitable[None]]) -> AskPulse:
    async def due() -> list[str]:
        return [table_id.value for table_id in await run_in_threadpool(steps.due_asks)]

    async def pulse(table_id: str) -> bool:
        for account_id in await run_in_threadpool(steps.pulse_due_ask, TableId(table_id)):
            await tell(table_id, account_id)
        return False

    return AskPulse(due, pulse)


def _end_answers(steps: ServerSteps) -> EndAnswers:
    async def lapse(table_id: str) -> EndAnswerLapse:
        return await run_in_threadpool(steps.lapse_end_answers, TableId(table_id))

    return EndAnswers(lapse)


def _empty_table(settings: ServerSettings, steps: ServerSteps) -> EmptyTable:
    async def end(table_id: str, attendance: AbstractContextManager[Attendance | None]) -> bool:
        return await run_in_threadpool(
            steps.end_empty_table, TableId(table_id), attendance, settings.empty_table_seconds
        )

    async def note(table_id: str, attendance: AbstractContextManager[Attendance | None]) -> bool:
        return await run_in_threadpool(steps.note_presence, TableId(table_id), attendance, settings.empty_table_seconds)

    async def due() -> list[str]:
        return [
            table_id.value for table_id in await run_in_threadpool(steps.due_empty_tables, settings.empty_table_seconds)
        ]

    async def unstamped() -> list[str]:
        return [table_id.value for table_id in await run_in_threadpool(steps.unstamped_tables)]

    return EmptyTable(end, note, due, unstamped)


def _standing_signal(tables: TableService) -> StandingSignal:
    async def tell(table_id: str, account_id: str) -> None:
        await run_in_threadpool(tables.tell_standing_after_stream, TableId(table_id), account_id)

    return tell


def _presence(
    settings: ServerSettings,
    tables: TableService,
    steps: ServerSteps,
    clock: Callable[[], float],
    scheduler: Scheduler,
    wakes: WakeList,
    pods: PodLinks,
    changes: ResourceChanges,
    issuer: str,
) -> Presence:
    return Presence(
        _chair_hold(settings, steps, clock, scheduler),
        _next_deal(steps),
        _empty_table(settings, steps),
        _ask_pulse(steps, view_changed_signal(changes, issuer)),
        _agent_leases(tables, pods.place_store, issuer),
        wakes,
        pods.stream_leases,
        _end_answers(steps),
        _standing_signal(tables),
        changes,
        pods.timers,
    )


def _include_edge_routers(
    app: FastAPI,
    settings: ServerSettings,
    tables: TableService,
    pages: BuiltPages,
    database_ready: Callable[[], Awaitable[bool]],
    pod_alive: Callable[[], bool],
) -> None:
    app.include_router(create_router(pages, database_ready, pod_alive))
    app.add_exception_handler(HTTPException, unknown_address_handler(pages))
    app.include_router(create_account_router(settings.oidc_issuer))
    app.include_router(create_call_router(settings.call_origin, settings.oidc_issuer, tables))


def _include_table_routers(
    app: FastAPI,
    tables: TableService,
    pages: BuiltPages,
    presence: Presence,
    reactions: ReactionLog,
    wakes: WakeList,
    issuer: str,
) -> None:
    app.include_router(create_seating_router(tables, presence, reactions, wakes, issuer_account_page(issuer)))
    app.include_router(create_stopping_router(tables, presence, reactions))
    app.include_router(create_tables_router(tables, pages.shell, presence, reactions))


def _include_stream_routers(
    app: FastAPI,
    settings: ServerSettings,
    tables: TableService,
    presence: Presence,
    reactions: ReactionLog,
    wakes: WakeList,
    slots: StreamSlots,
    session_transaction: SessionTransaction,
    heartbeat_seconds: float,
) -> None:

    def attention_of(table_id: str, account_id: str) -> StreamSource:
        return AttentionSource(tables, presence, wakes, account_id, settings.paused_table_days, table_id)

    app.include_router(
        create_streams_router(tables, presence, reactions, session_transaction, slots, heartbeat_seconds, attention_of)
    )
    app.include_router(
        create_lobby_router(
            tables, presence, wakes, session_transaction, slots, heartbeat_seconds, settings.paused_table_days
        )
    )


def _end_streams(presence: Presence, changes: ResourceChanges) -> None:
    """What a stop of the server ends, in one step of the event loop before the socket closes: the table and lobby
    streams and the agents' listens.
    """
    presence.stop()
    changes.end_listens()


def _include_account_routers(app: FastAPI, rule_sets: RuleSetService, web_push: WebPush, public_origin: str) -> None:
    app.include_router(create_rule_sets_router(rule_sets))
    app.include_router(create_web_push_router(web_push.subscriptions, web_push.sender, public_origin=public_origin))


def _include_table_sub_routers(
    app: FastAPI,
    settings: ServerSettings,
    tables: TableService,
    presence: Presence,
    reactions: ReactionLog,
    looks: LookManifests,
) -> None:
    app.include_router(create_auction_router(tables, presence, reactions))
    app.include_router(create_declaring_router(tables, presence, reactions))
    app.include_router(create_pushing_router(tables, presence, reactions))
    app.include_router(create_playing_router(tables, presence, reactions))
    app.include_router(create_kontra_router(tables, presence, reactions))
    app.include_router(create_ready_router(tables, presence, reactions))
    app.include_router(create_series_end_router(tables, presence, reactions))
    app.include_router(create_abort_router(tables, presence, reactions))
    app.include_router(create_style_router(tables, presence, reactions, looks.styles))
    app.include_router(create_reacting_router(tables, presence, reactions, looks.objects))
    app.include_router(create_game_list_router(tables))
    app.include_router(create_paused_router(tables, settings.paused_table_days))


def _refuse_invalid_request(_request: Request, refusal: Exception) -> JSONResponse:
    # The refused input stays out of the answer: text with a lone surrogate cannot be encoded as UTF-8.
    problems = cast("RequestValidationError", refusal).errors()
    kept = [{key: value for key, value in problem.items() if key != "input"} for problem in problems]
    return JSONResponse({"detail": jsonable_encoder(kept)}, status_code=422)


async def _end_unplayed_tables(
    settings: ServerSettings, tables: TableService, presence: Presence, *, at_start: bool
) -> int:
    """End every table whose days without a deal or step of play are up and wake its streams, and return how many
    ended. A table that fails is skipped and retried by the next run, except at the start, where the failure stops the
    server.
    """
    days = settings.paused_table_days
    ended_count = 0
    for table_id in await run_in_threadpool(tables.unplayed_tables, days):
        try:
            ended = await run_in_threadpool(tables.end_unplayed_table, table_id, days, presence.writing())
        except Exception as failure:
            if at_start:
                raise
            # The failure's message may carry an account id, so only its type is logged.
            log.error("unplayed_table_end.failed", table_id=table_id.value, error_type=type(failure).__name__)
            continue
        if ended:
            presence.wake_table(table_id.value)
            ended_count += 1
    return ended_count


async def _watch_pending_end_answers(steps: ServerSteps, presence: Presence) -> None:
    presence.end_answer_watch.watch_all(await run_in_threadpool(steps.pending_end_answers))


def _recover_end_answers(steps: ServerSteps, presence: Presence, scheduler: Scheduler, period_seconds: float) -> None:
    """Every `period_seconds` arm the minute of each stored proposal that has no timer on this pod; a failed read is
    logged by its type, and the next round reads again.
    """

    async def recover() -> None:
        try:
            await _watch_pending_end_answers(steps, presence)
        except Exception as failure:
            log.error("end_answers_read.failed", error_type=type(failure).__name__)
        if not presence.stopped:
            scheduler.schedule(period_seconds, recover)

    scheduler.schedule(period_seconds, recover)


async def _forget_ended_tables(settings: ServerSettings, tables: TableService) -> int:
    return await run_in_threadpool(tables.forget_ended_tables, settings.ended_table_days)


def _session_forgetter(app: FastAPI, delete_expired: Callable[[datetime], int]) -> Callable[[], Awaitable[int]]:
    """The call that deletes the sessions expired by webauth's clock and returns how many went; every pod runs it, and
    a repeat deletes none.
    """

    async def forget() -> int:
        now = datetime.fromtimestamp(installed_web_auth_config(app).wall_clock(), UTC)
        return await run_in_threadpool(delete_expired, now)

    return forget


async def _swept(step: Callable[[], Awaitable[int]], log_failure: Callable[[str], None]) -> int | None:
    """Run one step of a sweep and return its count; a failure is logged by its type and counts nothing, and the next
    step and the next sweep still run.
    """
    try:
        return await step()
    except Exception as failure:
        log_failure(type(failure).__name__)
        return None


def _sweep_tables(
    settings: ServerSettings,
    tables: TableService,
    presence: Presence,
    scheduler: Scheduler,
    forget_expired_sessions: Callable[[], Awaitable[int]],
    period_seconds: float,
) -> None:
    line = RunLine()

    async def sweep() -> None:
        step = StepTimer("table_sweep.ended", RUN_LOGGER)
        ended = await _swept(
            lambda: _end_unplayed_tables(settings, tables, presence, at_start=False),
            lambda failure: log.error("unplayed_tables_read.failed", error_type=failure),
        )
        forgotten_tables = await _swept(
            lambda: _forget_ended_tables(settings, tables),
            lambda failure: log.error("ended_tables_forget.failed", error_type=failure),
        )
        forgotten_sessions = await _swept(
            forget_expired_sessions, lambda failure: log.error("expired_sessions_forget.failed", error_type=failure)
        )
        counts = {
            "ended_table_count": ended or 0,
            "forgotten_table_count": forgotten_tables or 0,
            "forgotten_session_count": forgotten_sessions or 0,
        }
        line.written(step, counts, failed=None in (ended, forgotten_tables, forgotten_sessions))
        if not presence.stopped:
            scheduler.schedule(period_seconds, sweep)

    scheduler.schedule(period_seconds, sweep)


def _log_if_failed(lapses: asyncio.Task[NoReturn]) -> None:
    """A pod that stops serving the lapsed leases still hears its streams' heartbeats, which re-read who is present;
    only the wake of a dead pod's table is late.
    """
    if not lapses.cancelled():
        log.error("stream_lapses.stopped", error_type=type(lapses.exception()).__name__)


def _serving(
    settings: ServerSettings,
    tables: TableService,
    steps: ServerSteps,
    presence: Presence,
    scheduler: Scheduler,
    delete_expired_sessions: Callable[[datetime], int],
    rounds: ServerRounds,
    shared_wakes: SharedWakes,
    wakes: WakeList,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def while_serving(serving: FastAPI) -> AsyncGenerator[None]:
        # The wakes come first: a pod that serves before it hears them may show a state another pod has changed.
        async with shared_wakes.following(wakes, resynced=presence.note_unstamped_tables_soon):
            await _watch_pending_end_answers(steps, presence)
            _recover_end_answers(steps, presence, scheduler, rounds.end_answer_recovery_seconds)
            await _end_unplayed_tables(settings, tables, presence, at_start=True)
            await _forget_ended_tables(settings, tables)
            forget_expired_sessions = _session_forgetter(serving, delete_expired_sessions)
            await forget_expired_sessions()
            _sweep_tables(settings, tables, presence, scheduler, forget_expired_sessions, rounds.unplayed_sweep_seconds)
            # The holds, pauses, asks and waits are stored, so the first sweeps act on those due while no pod ran.
            presence.start_sweeps()
            lapses = asyncio.create_task(presence.serve_lapses())
            lapses.add_done_callback(_log_if_failed)
            try:
                # The lapses of agents' leases stop before the presence does, so a handler that is cut comes back on a
                # pod that still runs.
                async with presence.serving_agent_leases(), serving.state.mcp_front.running():
                    log.info("process.ready")
                    yield
            finally:
                lapses.cancel()
                presence.stop()
                await presence.finish_writes()
                await asyncio.gather(lapses, return_exceptions=True)

    return while_serving


def _new_app(lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_exception_handler(RequestValidationError, _refuse_invalid_request)
    return app


def _mount_agent_front(
    app: FastAPI,
    settings: ServerSettings,
    tables: TableService,
    presence: Presence,
    changes: ResourceChanges,
    issuer: str,
) -> McpAccess:
    mcp = mount_mcp(
        app,
        issuer,
        settings.public_origin,
        presence.agent_heard,
        member_front(tables, presence, changes),
        settings.realm,
    )
    app.state.mcp_front = mcp.front
    return mcp


def create_app(
    settings: ServerSettings,
    *,
    page_build: Path,
    tables: TableService,
    rule_sets: RuleSetService,
    web_push: WebPush,
    person_holdings: Callable[[Callable[[Departed], None]], PersonHoldings],
    stores: SignInPorts,
    pods: PodLinks,
    issuer_calls: IssuerCalls = ISSUER_OVER_HTTPS,
    heartbeat_seconds: float = STREAM_HEARTBEAT_SECONDS,
    clocks: Clocks = STANDARD_CLOCKS,
    rounds: ServerRounds = STANDARD_ROUNDS,
    database_ready: Callable[[], Awaitable[bool]] = _always_ready,
) -> FastAPI:
    sign_in_configs = build_sign_in_configs(settings, pods.rate_limits, issuer_calls, clocks.wall)
    pages = load_built_pages(page_build)
    looks = read_look_manifests(page_build)

    auth = _build_web_auth(sign_in_configs, issuer_calls, stores, pages, settings.call_origin)
    relying_party = auth.relying_party

    changes = pods.resource_changes(pods.place_store)
    # Wrapped first, so the timers' commands capture the service that tells agents.
    tables = _admitting(_telling_agents(tables, changes, relying_party.issuer), pods.sharing_list, relying_party.issuer)
    # One scheduler serves the presence, so stopping it cancels the chair holds' timers.
    scheduler = clocks.chair_scheduler if clocks.chair_scheduler is not None else LoopScheduler()
    shared_wakes = SharedWakes(pods.wake_channel, end_process=pods.end_process)
    wakes = WakeList(shared_wakes.publish)
    slots = StreamSlots(settings.streams_per_account)
    steps = tables.server_steps()
    presence = _presence(settings, tables, steps, clocks.chair, scheduler, wakes, pods, changes, relying_party.issuer)
    roster = _agent_roster(changes, relying_party, presence.agent_leases, sign_in_configs)

    serving = _serving(settings, tables, steps, presence, scheduler, stores.delete_expired, rounds, shared_wakes, wakes)
    app = _new_app(serving)
    _include_edge_routers(app, settings, tables, pages, database_ready, presence.alive)
    _include_table_routers(app, tables, pages, presence, pods.reactions, wakes, relying_party.issuer)
    caller_groups = _caller_groups(relying_party, sign_in_configs, stores, pods.held_answers)
    app.include_router(create_calling_router(tables, presence, roster, caller_groups))
    _include_account_routers(app, rule_sets, web_push, settings.public_origin)
    _include_table_sub_routers(app, settings, tables, presence, pods.reactions, looks)
    app.include_router(create_nudging_router(tables, presence, view_changed_signal(changes, relying_party.issuer)))
    _include_stream_routers(
        app, settings, tables, presence, pods.reactions, wakes, slots, stores.session_transaction, heartbeat_seconds
    )
    app.state.stop_streams = partial(_end_streams, presence, changes)
    app.include_router(create_pages_router(pages))
    mcp = _mount_agent_front(app, settings, tables, presence, changes, relying_party.issuer)
    install_web_auth(
        auth,
        app,
        bearer=mcp.bearer_gate,
        people_client_id=settings.realm.people_client_id,
        holdings=person_holdings(partial(_tell_left, tables, presence)),
    )
    return app
