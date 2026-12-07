import base64
import hashlib
import http.client
import random
import socket
import ssl
import threading
import time
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from functools import cache
from typing import TYPE_CHECKING, Any

import pytest
import trustme
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from webauth.config import installed_web_auth_config

from skat.host.app import UNPLAYED_SWEEP_SECONDS, Clocks, ServerRounds, create_app
from skat.host.main import streams_ending_server, uvicorn_options
from skat.store.migrate import ReadinessProbe, create_store_engine
from skat.store.rule_sets import PostgresRuleSets
from skat.store.sign_in import PostgresSignInStores
from skat.store.tables import PostgresTableTransactions
from skat.table.rule_sets import RuleSetService
from skat.table.service import TableService
from skat.web.constants import STREAM_HEARTBEAT_SECONDS
from skat.web.routes import BUILD_DIRECTORY
from skat.web.sign_in import LoggingAuditSink
from tests.support.in_memory_stores import single_pod
from tests.support.polling import poll_until
from tests.support.postgres import created_database, migrated_template
from tests.support.sign_in_settings import build_sign_in_settings
from tests.support.skat_issuer import SkatIssuer

if TYPE_CHECKING:
    import datetime
    from collections.abc import Callable, Iterator, MutableSequence
    from pathlib import Path

    from _typeshed import SupportsLenAndGetItem
    from agents.sharing import SharingList
    from sqlalchemy import Engine

    from skat.web.presence_scheduler import Scheduler
    from tests.support.sign_in_settings import SignInSettings

LOOPBACK_HOST = "127.0.0.1"
# The site a call page and Skat share when a test frames Skat; its hosts resolve to loopback.
FRAME_SITE = "frame.localhost"

READINESS_DEADLINE_SECONDS = 20
SERVER_STOP_TIMEOUT_SECONDS = 10
# A stream tick this short brings a game listed through the store to the open pages without a reload.
STORE_READ_SECONDS = 0.1


def _debug_dump(server: Any) -> None:  # DEBUG-1246
    import asyncio, io, os, sys, traceback
    out = io.StringIO()
    for ident, frame in sys._current_frames().items():
        out.write(f"--- thread {ident}\n")
        traceback.print_stack(frame, file=out)
    loop = server.servers[0]._loop if server.servers else None
    if loop is not None:
        for task in asyncio.all_tasks(loop):
            out.write(f"--- task {task!r}\n")
            task.print_stack(file=out)
    path = os.environ.get("DEBUG_1246_DIR", "/tmp") + f"/dump-{os.getpid()}-{time.time():.0f}.txt"
    with open(path, "w") as dump:
        dump.write(out.getvalue())


def listening_loopback_socket(port: int = 0) -> socket.socket:
    """A socket listening on loopback, on a free port unless `port` is given.

    The one who serves takes the socket as it is, so the port is never free between choosing it and serving on it.
    """
    listener = socket.socket()
    try:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((LOOPBACK_HOST, port))
        listener.listen()
    except OSError:
        listener.close()
        raise
    return listener


def listener_port(listener: socket.socket) -> int:
    return int(listener.getsockname()[1])


@dataclass(frozen=True)
class LoopbackCertificate:
    """The loopback address's certificate, so the page is served over https like Skat's public origin.

    A throwaway authority issues it, and every client of the tests trusts that authority alone.
    """

    authority: trustme.CA
    leaf: trustme.LeafCert

    def write_key_and_chain(self, directory: Path) -> Path:
        """The leaf's key and certificate chain in one file of `directory`, as a server loads them."""
        key_and_chain = directory / "key-and-chain.pem"
        self.leaf.private_key_and_cert_chain_pem.write_to_path(key_and_chain)
        return key_and_chain

    def write_authority(self, directory: Path) -> Path:
        """The authority's certificate in one file of `directory`, as a client trusts it."""
        authority = directory / "authority.pem"
        self.authority.cert_pem.write_to_path(authority)
        return authority

    def client_context(self) -> ssl.SSLContext:
        """A client's TLS context: it trusts the authority alone, checks the name and speaks TLS 1.2 or newer."""
        context = ssl.create_default_context(cadata=self.authority.cert_pem.bytes().decode())
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        return context

    def public_key_hash(self) -> str:
        """The base64 SHA-256 of the leaf's public key, the form Chromium takes a key to trust in."""
        leaf = x509.load_pem_x509_certificate(self.leaf.cert_chain_pems[0].bytes())
        public_key = leaf.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        return base64.b64encode(hashlib.sha256(public_key).digest()).decode()


@cache
def loopback_certificate() -> LoopbackCertificate:
    """The session's one certificate for every name a test serves Skat under; each test process issues its own."""
    authority = trustme.CA()
    return LoopbackCertificate(authority, authority.issue_cert(LOOPBACK_HOST, f"*.{FRAME_SITE}"))


@dataclass(frozen=True)
class LoopbackSignIn:
    """The sign-in of a Skat on a free loopback port, its issuer a fake.

    `listener` is the port's socket, which the first start of Skat serves on.
    """

    host: str
    port: int
    listener: socket.socket
    sign_in: SignInSettings
    issuer: SkatIssuer


def loopback_sign_in(
    directory: Path, host: str = LOOPBACK_HOST, **overrides: str | int | Path | None
) -> LoopbackSignIn:
    """Skat's sign-in on a free port; `host` is the name its public origin carries and it listens on loopback."""
    listener = listening_loopback_socket()
    port = listener_port(listener)
    sign_in = build_sign_in_settings(
        directory,
        **{
            "host": LOOPBACK_HOST,
            "port": port,
            "public_origin": f"https://{host}:{port}",
            "trusted_proxies": LOOPBACK_HOST,
            **overrides,
        },
    )
    return LoopbackSignIn(host, port, listener, sign_in, SkatIssuer(sign_in))


class AlwaysTheSameDeal(random.Random):
    """A source that draws the same dealer and shuffles the same deck on every draw, whatever was drawn before."""

    def __init__(self, deal_seed: int) -> None:
        super().__init__()
        self._deal_seed = deal_seed

    def choice[Item](self, seq: SupportsLenAndGetItem[Item]) -> Item:
        self.seed(self._deal_seed)
        return super().choice(seq)

    def shuffle(self, x: MutableSequence[Any]) -> None:
        self.seed(self._deal_seed)
        super().shuffle(x)


class RunningServer:
    """Skat served over https on a loopback address, stopped and started the way `skat serve` does it.

    `stores` and `config` belong to the process now running; `restart` replaces them with a new process's. The stores
    are Skat's own over the database, so a restart keeps every account and session.
    """

    def __init__(
        self,
        loopback: LoopbackSignIn,
        tls_directory: Path,
        engine: Engine,
        page_build_directory: Path,
        random_source: random.Random | None = None,
        heartbeat_seconds: float = STREAM_HEARTBEAT_SECONDS,
        unplayed_sweep_seconds: float = UNPLAYED_SWEEP_SECONDS,
        chair_clock: Callable[[], float] = time.monotonic,
        chair_scheduler: Scheduler | None = None,
        now: Callable[[], datetime.datetime] | None = None,
        sharing_list: Callable[[], SharingList | None] | None = None,
    ) -> None:
        self.host = loopback.host
        self.base_url = f"https://{loopback.host}:{loopback.port}"
        self.issuer = loopback.issuer
        self.engine = engine
        self._loopback = loopback
        self._listener: socket.socket | None = loopback.listener
        self._page_build_directory = page_build_directory
        self._random_source = random_source
        self._heartbeat_seconds = heartbeat_seconds
        self._unplayed_sweep_seconds = unplayed_sweep_seconds
        self._chair_clock = chair_clock
        self._chair_scheduler = chair_scheduler
        self._now = now
        self._sharing_list = sharing_list
        self._key_and_chain = loopback_certificate().write_key_and_chain(tls_directory)

    def start(self) -> None:
        # A restart serves on the port again, and only the first start has the listener of the sign-in.
        listener = self._listener or listening_loopback_socket(self._loopback.sign_in.settings.port)
        self._listener = None
        try:
            self.stores = PostgresSignInStores(self.engine, audit=LoggingAuditSink())
            app = create_app(
                self._loopback.sign_in.settings,
                page_build=self._page_build_directory,
                tables=TableService(
                    PostgresTableTransactions(self.engine),
                    random_source=self._random_source,
                    **({} if self._now is None else {"now": self._now}),
                ),
                rule_sets=RuleSetService(PostgresRuleSets(self.engine)),
                stores=self.stores,
                issuer_calls=self.issuer.calls,
                heartbeat_seconds=self._heartbeat_seconds,
                rounds=ServerRounds(unplayed_sweep_seconds=self._unplayed_sweep_seconds),
                clocks=Clocks(chair=self._chair_clock),
                chair_scheduler=self._chair_scheduler,
                database_ready=ReadinessProbe.over(self.engine),
                **single_pod(sharing_list=self._sharing_list),
            )
            self.config = installed_web_auth_config(app)
            options = uvicorn_options(self._loopback.sign_in.settings)
            options["ssl_certfile"] = str(self._key_and_chain)
            self._server = streams_ending_server(app, **options)
            self._thread = threading.Thread(target=self._server.run, args=([listener],), daemon=True)
            self._thread.start()
        except BaseException:
            listener.close()
            raise

        def started() -> bool:
            if not self._server.started and not self._thread.is_alive():
                pytest.fail("Skat exited before it started")
            return self._server.started

        poll_until(started, within=READINESS_DEADLINE_SECONDS, what="Skat's start")

    def stop(self, *, while_stopping: Callable[[], None] = lambda: None) -> None:
        """Signals the process to stop, runs `while_stopping`, and waits until the process has ended.

        Over https the process also waits for each browser to answer the close of its connection, which Skat's
        plain http behind the ingress does not, so how long the stop takes is not a property of Skat.
        """
        self._server.should_exit = True
        while_stopping()
        self._thread.join(timeout=2.5)
        if self._thread.is_alive():
            _debug_dump(self._server)
        self._thread.join(timeout=SERVER_STOP_TIMEOUT_SECONDS)
        assert not self._thread.is_alive(), f"Skat did not stop within {SERVER_STOP_TIMEOUT_SECONDS} seconds"

    def restart(self, *, while_stopping: Callable[[], None]) -> None:
        """Stops Skat, then starts a new process on the same database, address and issuer.

        The new process starts with the sessions the database holds, as after an update. `while_stopping` runs as in
        `stop`.
        """
        self.stop(while_stopping=while_stopping)
        self.start()

    def connection(self) -> http.client.HTTPSConnection:
        """A new connection to Skat that trusts its certificate."""
        return http.client.HTTPSConnection(
            self.host, self._loopback.port, context=loopback_certificate().client_context()
        )


@contextmanager
def running_skat(
    loopback: LoopbackSignIn,
    tls_directory: Path,
    engine: Engine,
    page_build_directory: Path = BUILD_DIRECTORY,
    random_source: random.Random | None = None,
    heartbeat_seconds: float = STREAM_HEARTBEAT_SECONDS,
    unplayed_sweep_seconds: float = UNPLAYED_SWEEP_SECONDS,
    chair_clock: Callable[[], float] = time.monotonic,
    chair_scheduler: Scheduler | None = None,
    now: Callable[[], datetime.datetime] | None = None,
    sharing_list: Callable[[], SharingList | None] | None = None,
) -> Iterator[RunningServer]:
    """Serve Skat over https on `loopback`.

    The page comes from `page_build_directory`, so a test can serve a copy it changes; `random_source` replaces the
    source the table service deals and draws the dealer from; `heartbeat_seconds` is the stream's idle tick;
    `unplayed_sweep_seconds` is how often the server looks for dealt tables nobody has played at for the days;
    `chair_clock` is the clock of the chair holds, which a test that lets a minute pass moves itself;
    `chair_scheduler` runs their timers and the pause before a next deal, which a test that checks a passed-in hand
    holds back, and is the event loop's timers when None; `now` is the clock the table service stamps with, the
    system's when None; `sharing_list` reads the list of who said yes to agents, and without it Skat admits as an app
    that has not adopted the list.
    """
    server = RunningServer(
        loopback,
        tls_directory,
        engine,
        page_build_directory,
        random_source,
        heartbeat_seconds=heartbeat_seconds,
        unplayed_sweep_seconds=unplayed_sweep_seconds,
        chair_clock=chair_clock,
        chair_scheduler=chair_scheduler,
        now=now,
        sharing_list=sharing_list,
    )
    server.start()
    try:
        yield server
    finally:
        server.stop()


# The wait after which a table nobody is at ends, short enough for a test to wait it out.
EMPTY_TABLE_SECONDS = 2
ENDS_WITHIN_SECONDS = EMPTY_TABLE_SECONDS + 20


def skat_on_new_database(
    directories: pytest.TempPathFactory,
    random_source: random.Random | None = None,
    heartbeat_seconds: float = STREAM_HEARTBEAT_SECONDS,
    unplayed_sweep_seconds: float = UNPLAYED_SWEEP_SECONDS,
    chair_clock: Callable[[], float] = time.monotonic,
    chair_scheduler: Scheduler | None = None,
    now: Callable[[], datetime.datetime] | None = None,
    sharing_list: Callable[[], SharingList | None] | None = None,
    **settings_changes: float,
) -> AbstractContextManager[RunningServer]:
    """`skat_in_directory` over a directory of the session's temporary directories, for a fixture of a wider scope."""
    return skat_in_directory(
        directories.mktemp("server"),
        random_source,
        heartbeat_seconds,
        unplayed_sweep_seconds,
        chair_clock,
        chair_scheduler,
        now,
        sharing_list,
        **settings_changes,
    )


@contextmanager
def skat_in_directory(
    directory: Path,
    random_source: random.Random | None = None,
    heartbeat_seconds: float = STREAM_HEARTBEAT_SECONDS,
    unplayed_sweep_seconds: float = UNPLAYED_SWEEP_SECONDS,
    chair_clock: Callable[[], float] = time.monotonic,
    chair_scheduler: Scheduler | None = None,
    now: Callable[[], datetime.datetime] | None = None,
    sharing_list: Callable[[], SharingList | None] | None = None,
    **settings_changes: float,
) -> Iterator[RunningServer]:
    """Skat on a free loopback port over a database of its own, its issuer a fake.

    `settings_changes` replace server settings, as a test that needs a short chair hold does; `random_source`
    replaces the source Skat deals from; `heartbeat_seconds` is the streams' idle tick, which a test that proves a
    wake sets so long that no heartbeat can stand in for it; `unplayed_sweep_seconds`, `chair_clock`,
    `chair_scheduler`, `now` and `sharing_list` are as in `running_skat`.
    """
    sign_in_directory = directory / "sign-in"
    tls_directory = directory / "tls"
    sign_in_directory.mkdir()
    tls_directory.mkdir()
    loopback = loopback_sign_in(sign_in_directory)
    settings = loopback.sign_in.settings.model_copy(update=settings_changes)
    loopback = replace(loopback, sign_in=replace(loopback.sign_in, settings=settings))
    with migrated_template() as template, created_database(template) as database_url:
        engine = create_store_engine(database_url)
        try:
            with running_skat(
                loopback,
                tls_directory,
                engine,
                random_source=random_source,
                heartbeat_seconds=heartbeat_seconds,
                unplayed_sweep_seconds=unplayed_sweep_seconds,
                chair_clock=chair_clock,
                chair_scheduler=chair_scheduler,
                now=now,
                sharing_list=sharing_list,
            ) as server:
                yield server
        finally:
            engine.dispose()


def server_of_its_own(tmp_path_factory: pytest.TempPathFactory) -> Iterator[RunningServer]:
    """A Skat on a database of its own, for a fixture whose server nobody else's test shares."""
    with skat_on_new_database(tmp_path_factory) as server:
        yield server
