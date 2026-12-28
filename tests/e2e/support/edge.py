"""A stand-in for the edge in front of Skat: a TLS proxy that answers 502 while Skat is down.

The edge provider answers 502 when the origin refuses connections, as during a release.
"""

import asyncio
import ssl
import threading
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from skat.store.migrate import create_store_engine
from tests.e2e.support.server import (
    LOOPBACK_HOST,
    RunningServer,
    listener_port,
    listening_loopback_socket,
    loopback_certificate,
    loopback_sign_in,
    running_skat,
)
from tests.support.postgres import created_database, migrated_template

if TYPE_CHECKING:
    import socket
    from collections.abc import Iterator
    from pathlib import Path

    import pytest

BAD_GATEWAY: Final = b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
READ_SIZE: Final = 65536
REQUEST_HEAD_SECONDS: Final = 5
THREAD_STOP_SECONDS: Final = 10
START_SECONDS: Final = 10


async def _relay(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Copies bytes until the reader ends or either side fails."""
    with suppress(OSError):
        while chunk := await reader.read(READ_SIZE):
            writer.write(chunk)
            await writer.drain()


async def _answer_bad_gateway(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    with suppress(OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, TimeoutError):
        await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), REQUEST_HEAD_SECONDS)
    with suppress(OSError):
        writer.write(BAD_GATEWAY)
        await writer.drain()
    writer.close()


class Edge:
    """Listens on `listener` with Skat's certificate, relays to Skat on `backend_port`, and counts its 502s."""

    def __init__(self, listener: socket.socket, backend_port: int, certificate_directory: Path) -> None:
        self.port = listener_port(listener)
        self._listener = listener
        self.bad_gateways = 0
        self._backend_port = backend_port
        self._certificate_directory = certificate_directory
        self._started = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop: asyncio.Event | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=asyncio.run, args=(self._serve(),), daemon=True)
        self._thread.start()
        if not self._started.wait(START_SECONDS):
            message = f"the edge did not listen within {START_SECONDS} seconds"
            raise RuntimeError(message)

    def stop(self) -> None:
        if self._loop is not None and self._stop is not None:
            self._loop.call_soon_threadsafe(self._stop.set)
        if self._thread is not None:
            self._thread.join(timeout=THREAD_STOP_SECONDS)

    async def _serve(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop = asyncio.Event()
        try:
            server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            server_context.load_cert_chain(loopback_certificate().write_key_and_chain(self._certificate_directory))
            server = await asyncio.start_server(self._handle, sock=self._listener, ssl=server_context)
        except Exception:
            self._listener.close()
            raise
        self._started.set()
        await self._stop.wait()
        server.close()

    async def _handle(self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter) -> None:
        try:
            backend_reader, backend_writer = await asyncio.open_connection(
                LOOPBACK_HOST, self._backend_port, ssl=loopback_certificate().client_context()
            )
        except OSError:
            self.bad_gateways += 1
            await _answer_bad_gateway(client_reader, client_writer)
            return
        relays = {
            asyncio.ensure_future(_relay(client_reader, backend_writer)),
            asyncio.ensure_future(_relay(backend_reader, client_writer)),
        }
        _, pending = await asyncio.wait(relays, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        client_writer.close()
        backend_writer.close()


@dataclass(frozen=True)
class BehindEdge:
    server: RunningServer
    edge: Edge


@contextmanager
def skat_behind_an_edge(directories: pytest.TempPathFactory) -> Iterator[BehindEdge]:
    """Skat on a free port behind an edge stand-in, which the pages address as Skat's public origin."""
    edge_listener = listening_loopback_socket()
    edge_port = listener_port(edge_listener)
    loopback = loopback_sign_in(directories.mktemp("sign-in"), public_origin=f"https://{LOOPBACK_HOST}:{edge_port}")
    # Skat listens on its own port; the pages reach it through the edge, so their address is the edge's port.
    public = replace(loopback, port=edge_port)
    edge = Edge(edge_listener, loopback.port, directories.mktemp("edge-tls"))
    with migrated_template() as template, created_database(template) as database_url:
        engine = create_store_engine(database_url)
        try:
            with running_skat(public, directories.mktemp("tls"), engine) as server:
                edge.start()
                try:
                    yield BehindEdge(server, edge)
                finally:
                    edge.stop()
        finally:
            engine.dispose()
