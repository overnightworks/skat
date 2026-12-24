import argparse
import logging
import signal
from contextlib import contextmanager
from functools import partial
from typing import TYPE_CHECKING, Final, NotRequired, TypedDict, Unpack

import logline
import structlog
import uvicorn
from sqlalchemy.engine import make_url

from skat.host.app import STANDARD_CLOCKS, PodLinks, WebPush, create_app
from skat.store.migrate import ReadinessProbe, create_store_engine, migrate, require_served_revision
from skat.store.people import SkatPersonHoldings
from skat.store.redis_clients import (
    shared_held_answers,
    shared_place_store,
    shared_rate_limits,
    shared_reactions,
    shared_stream_leases,
    shared_wake_channel,
)
from skat.store.rule_sets import PostgresRuleSets
from skat.store.sign_in import PostgresSignInStores
from skat.store.tables import PostgresTableTransactions
from skat.store.web_push_subscriptions import PostgresWebPushSubscriptions
from skat.table.rule_sets import RuleSetService
from skat.table.service import TableService
from skat.web.constants import GRACEFUL_SHUTDOWN_SECONDS
from skat.web.presence_timers import PRODUCTION_TIMERS, PresenceTimers
from skat.web.routes import BUILD_DIRECTORY
from skat.web.secret_files import StartRefusedError, read_secret_file
from skat.web.settings import DatabaseSettings, ServerSettings, from_environment
from skat.web.sign_in import ISSUER_OVER_HTTPS, LoggingAuditSink
from skat.web_push.sender import VapidKey, WebPushSender

if TYPE_CHECKING:
    import socket
    from collections.abc import Callable, Generator, Sequence
    from pathlib import Path
    from types import FrameType

    import httpx2
    from fastapi import FastAPI
    from sqlalchemy import Engine
    from webauth.ports import WallClock
    from webauth.web_auth import IssuerCalls


# A push's whole send ends below uvicorn's bound on running work, so a stopping pod normally finishes it.
WEB_PUSH_TIME_LIMIT_SECONDS: Final = GRACEFUL_SHUTDOWN_SECONDS - 1

log = structlog.get_logger()
_STEP_LOGGER = logging.getLogger(__name__)


class UvicornOptions(TypedDict):
    host: str
    port: int
    proxy_headers: bool
    timeout_graceful_shutdown: int
    ssl_keyfile: NotRequired[str]
    ssl_certfile: NotRequired[str]


def uvicorn_options(settings: ServerSettings) -> UvicornOptions:
    return UvicornOptions(
        host=settings.host,
        port=settings.port,
        proxy_headers=False,
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
    )


class StreamsEndingServer(uvicorn.Server):
    """uvicorn's server that ends every open table stream before it waits for connections to close.

    uvicorn runs the app's lifespan shutdown only after that wait, and an open stream never finishes by
    itself, so the wait would run out and cancel each stream with an error in the log.
    """

    def __init__(self, config: uvicorn.Config, stop_streams: Callable[[], None]) -> None:
        super().__init__(config)
        self._stop_streams = stop_streams

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._stop_streams()
        await super().shutdown(sockets)


def streams_ending_server(app: FastAPI, **options: Unpack[UvicornOptions]) -> StreamsEndingServer:
    return StreamsEndingServer(
        uvicorn.Config(
            app,
            host=options["host"],
            port=options["port"],
            proxy_headers=options["proxy_headers"],
            log_config=None,
            timeout_graceful_shutdown=options["timeout_graceful_shutdown"],
            ssl_keyfile=options.get("ssl_keyfile"),
            ssl_certfile=options.get("ssl_certfile"),
        ),
        app.state.stop_streams,
    )


def serve(app: FastAPI, **options: Unpack[UvicornOptions]) -> None:
    streams_ending_server(app, **options).run()


def create_database_engine(settings: DatabaseSettings) -> Engine:
    """The store's engine on the database URL with the password from its file set into it."""
    password = read_secret_file(settings.database_password_file, "database_password_file")
    url = make_url(settings.database_url).set(password=password.get_secret_value())
    # The store takes a string; the rendered URL goes nowhere but into the engine.
    return create_store_engine(url.render_as_string(hide_password=False))


def web_push_sender(
    settings: ServerSettings,
    *,
    wall_clock: WallClock = STANDARD_CLOCKS.wall,
    time_limit_seconds: float = WEB_PUSH_TIME_LIMIT_SECONDS,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> WebPushSender:
    """The sender of web pushes: signed with the key in its file and naming the public origin as their contact."""
    pem = read_secret_file(settings.web_push_key_file, "web_push_key_file")
    key = VapidKey.from_pem(pem.get_secret_value())
    if key is None:
        raise StartRefusedError("web_push_key_file names no P-256 private key as PKCS#8 PEM")
    return WebPushSender(
        key,
        contact=settings.public_origin,
        wall_clock=wall_clock,
        time_limit_seconds=time_limit_seconds,
        transport=transport,
    )


def command_line_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skat")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "serve", help="start the server; it refuses a database that does not list its revision as served"
    )
    commands.add_parser("migrate", help="bring the database to the newest migration")
    return parser


def main(
    arguments: Sequence[str] | None = None,
    *,
    run_server: Callable[..., None] = serve,
    build_directory: Path = BUILD_DIRECTORY,
    presence_timers: PresenceTimers = PRODUCTION_TIMERS,
    issuer_calls: IssuerCalls = ISSUER_OVER_HTTPS,
) -> None:
    command = command_line_parser().parse_args(arguments).command
    logline.configure("skat")
    with _process_lifetime(command):
        _run(command, run_server, build_directory, presence_timers, issuer_calls)


@contextmanager
def _process_lifetime(command: str) -> Generator[None]:
    """Writes `process.started`, and `process.stopped` however the process ends, a SIGTERM included.

    uvicorn hands a SIGTERM back to the handler it found once it has shut down, and a default handler ends the
    process at once, past any `finally`; this one writes the line first and then ends the process the same way.
    """

    def stop_by_signal(signal_number: int, _frame: FrameType | None) -> None:
        log.info("process.stopped", command=command)
        signal.signal(signal_number, signal.SIG_DFL)
        signal.raise_signal(signal_number)

    log.info("process.started", command=command)
    previous_handler = signal.signal(signal.SIGTERM, stop_by_signal)
    try:
        yield
    finally:
        signal.signal(signal.SIGTERM, previous_handler)
        log.info("process.stopped", command=command)


def _run(
    command: str,
    run_server: Callable[..., None],
    build_directory: Path,
    presence_timers: PresenceTimers,
    issuer_calls: IssuerCalls,
) -> None:
    if command == "migrate":
        database = from_environment(DatabaseSettings)
        with logline.StepTimer("migration.ended", _STEP_LOGGER):
            migrate(create_database_engine(database), operator_account_id=database.operator_account_id)
        return
    settings = from_environment(ServerSettings)
    sender = web_push_sender(settings)
    engine = create_database_engine(settings)
    require_served_revision(engine)
    app = create_app(
        settings,
        page_build=build_directory,
        tables=TableService(PostgresTableTransactions(engine)),
        rule_sets=RuleSetService(PostgresRuleSets(engine)),
        web_push=WebPush(subscriptions=PostgresWebPushSubscriptions(engine), sender=sender),
        person_holdings=partial(SkatPersonHoldings, engine),
        stores=PostgresSignInStores(engine, audit=LoggingAuditSink()),
        pods=PodLinks(
            rate_limits=shared_rate_limits(settings.redis_url),
            wake_channel=shared_wake_channel(settings.redis_url),
            place_store=shared_place_store(settings.redis_url),
            stream_leases=shared_stream_leases(settings.redis_url, lasts=presence_timers.stream_lease_lasts),
            reactions=shared_reactions(settings.redis_url),
            held_answers=shared_held_answers(settings.redis_url),
            timers=presence_timers,
        ),
        issuer_calls=issuer_calls,
        database_ready=ReadinessProbe.over(engine),
    )
    run_server(app, **uvicorn_options(settings))


if __name__ == "__main__":
    main()
