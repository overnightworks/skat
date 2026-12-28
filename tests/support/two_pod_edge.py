"""The edge in front of two `skat serve` processes, over plain HTTP on the loopback: it keeps a client on the process
its route cookie names, spreads the others, takes a process out before it is stopped and answers with a fault on demand.
"""

import http.client
import json
import secrets
import socket
import threading
from collections import Counter
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from enum import Enum, auto
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any

from scripts.live_journey import ROUTE_COOKIE
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.tables import TABLE_EVENTS_SUFFIX
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.skat_process import LOOPBACK, REQUEST_TIMEOUT_SECONDS, STOP_DEADLINE_SECONDS

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

    from tests.support.skat_process import SkatProcess

# Longer than the stream's heartbeat, so the edge never ends a stream that is only quiet.
STREAM_SILENCE_SECONDS = 30
HOP_HEADERS = frozenset({"connection", "content-length", "transfer-encoding", "keep-alive"})


class Fault(Enum):
    BAD_GATEWAY = auto()  # answered 502 without reaching a process
    ANSWER_LOST = auto()  # the process does the request, the client's connection closes unanswered
    SILENT_STREAM = auto()  # a stream opens and never sends an event
    ANSWER_SKIPS_A_VERSION = auto()  # the process's table answer names one version more
    # Every open stream is cut and no stream opened from then on sends an event; the request that armed it is forwarded
    # only once a stream has asked to open again.
    STREAMS_CUT = auto()
    # Armed by a request, these strike the first table view a stream is sent from then on.
    # That stream ends after the view and no stream opened from then on sends an event; every other view waits until a
    # stream has asked to open again, so the end reaches the client before the other stream's view does.
    STREAM_ENDS = auto()
    VIEW_SKIPS_A_VERSION = auto()  # the view names one version more


@dataclass
class _Arranged:
    fault: Fault
    path_end: str
    once: bool


@dataclass
class _Pod:
    process: SkatProcess
    route: str = field(default_factory=lambda: secrets.token_hex(8))
    out: bool = False
    in_flight: int = 0


class TwoPodEdge(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, processes: Sequence[SkatProcess]) -> None:
        super().__init__((LOOPBACK, 0), _Forwarder)
        self.origin = f"http://{LOOPBACK}:{self.server_port}"
        self.requests = 0
        self.views = 0  # table views sent to streams
        self.table_change: Callable[[dict[str, Any]], object] | None = None  # made to every table answer and view
        self.series_list: bytes | None = None  # answered in place of every series list
        self.unrouted: Counter[int] = Counter()  # per pod, the requests that named no route
        self._pods = [_Pod(process) for process in processes]
        self._turns: Counter[str] = Counter()
        self._arranged: list[_Arranged] = []
        self._at_next_view: Fault | None = None
        self._streams: set[socket.socket] = set()
        self._reopen_awaited = False
        self._changed = threading.Condition()

    def take_out(self, index: int) -> None:
        """Send the process no further request and wait until it has answered those it has; its streams stay."""
        with self._changed:
            pod = self._pods[index]
            pod.out = True
            assert self._changed.wait_for(lambda: pod.in_flight == 0, timeout=STOP_DEADLINE_SECONDS)

    def put_back(self, index: int) -> None:
        """Route to the process again, under the name of a new pod."""
        with self._changed:
            self._pods[index].route = secrets.token_hex(8)
            self._pods[index].out = False

    def arrange(self, fault: Fault, path_end: str, *, once: bool = True) -> None:
        with self._changed:
            self._arranged.append(_Arranged(fault, path_end, once))

    def cut_streams(self) -> None:
        """End every open stream without its clean end."""
        with self._changed:
            for upstream in self._streams:
                with suppress(OSError):
                    upstream.shutdown(socket.SHUT_RDWR)

    def fault_for(self, path: str) -> Fault | None:
        with self._changed:
            self.requests += 1
            for arranged in self._arranged:
                if path.endswith(arranged.path_end):
                    if arranged.once:
                        self._arranged.remove(arranged)
                    if arranged.fault is Fault.SILENT_STREAM:
                        self._reopen_awaited = False
                        self._changed.notify_all()
                    if arranged.fault in {Fault.STREAM_ENDS, Fault.VIEW_SKIPS_A_VERSION}:
                        self._at_next_view = arranged.fault
                        return None
                    return arranged.fault
            return None

    def struck(self) -> Fault | None:
        """The armed fault of the view about to be sent, which strikes this view alone."""
        with self._changed:
            self.views += 1
            fault, self._at_next_view = self._at_next_view, None
            if fault is Fault.STREAM_ENDS:
                self._silence_reopening()
            else:
                self._changed.wait_for(lambda: not self._reopen_awaited, timeout=STOP_DEADLINE_SECONDS)
            return fault

    def cut_streams_until_reopening(self) -> None:
        """Cut every stream, silence those opened from now on and wait until one has asked to open."""
        with self._changed:
            self._silence_reopening()
            self.cut_streams()
            assert self._changed.wait_for(lambda: not self._reopen_awaited, timeout=STOP_DEADLINE_SECONDS)

    def _silence_reopening(self) -> None:
        self._arranged.append(_Arranged(Fault.SILENT_STREAM, TABLE_EVENTS_SUFFIX, once=False))
        self._reopen_awaited = True

    @contextmanager
    def pod_for(self, path: str, route: str | None) -> Iterator[tuple[_Pod, bool]]:
        """The process the request goes to, and whether the client must be told its route cookie."""
        with self._changed:
            serving = [pod for pod in self._pods if not pod.out]
            pod = next((each for each in serving if each.route == route), None)
            moved = pod is None
            if pod is None:
                # Each path takes its own turns, so no fixed order of requests keeps one path on one process.
                pod = serving[self._turns[path] % len(serving)]
                self._turns[path] += 1
            if route is None:
                self.unrouted[self._pods.index(pod)] += 1
            pod.in_flight += 1
        try:
            yield pod, moved
        finally:
            self.answered(pod)

    def answered(self, pod: _Pod) -> None:
        with self._changed:
            pod.in_flight -= 1
            self._changed.notify_all()

    def stream_opened(self, upstream: socket.socket) -> None:
        with self._changed:
            self._streams.add(upstream)

    def stream_closed(self, upstream: socket.socket) -> None:
        with self._changed:
            self._streams.discard(upstream)


def _changed_table(body: bytes, change: Callable[[dict[str, Any]], object]) -> bytes:
    """The JSON answer with the change made to it where it is a table's."""
    answer = json.loads(body)
    if "chairs" in answer:
        change(answer)
    return json.dumps(answer).encode()


def _a_version_on(table: bytes) -> bytes:
    return _changed_table(table, lambda answer: answer.update(version=answer["version"] + 1))


class _Forwarder(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: TwoPodEdge

    def log_message(self, *_arguments: object) -> None:
        pass

    def do_GET(self) -> None:
        self._forward()

    def do_POST(self) -> None:
        self._forward()

    def _forward(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length", 0)))
        fault = self.server.fault_for(self.path)
        if fault is Fault.BAD_GATEWAY:
            self._answer(502, [], b"")
            return
        if fault is Fault.SILENT_STREAM:
            self._head(200, [("Content-Type", "text/event-stream")], ("Transfer-Encoding", "chunked"))
            self.rfile.read(1)  # returns once the client has gone
            self.close_connection = True
            return
        if fault is Fault.STREAMS_CUT:
            self.server.cut_streams_until_reopening()
        cookies = SimpleCookie(self.headers.get("cookie", ""))
        route = cookies[ROUTE_COOKIE].value if ROUTE_COOKIE in cookies else None
        with self.server.pod_for(self.path, route) as (pod, moved):
            upstream = http.client.HTTPConnection(LOOPBACK, pod.process.port, timeout=REQUEST_TIMEOUT_SECONDS)
            headers = {name: value for name, value in self.headers.items() if name.lower() not in HOP_HEADERS}
            headers["Host"] = TEST_PUBLIC_ORIGIN.removeprefix("https://")
            if headers.get("origin") == self.server.origin:
                headers["origin"] = TEST_PUBLIC_ORIGIN
            upstream.request(self.command, self.path, body=body, headers=headers)
            sock = upstream.sock
            response = upstream.getresponse()
            answered = [(name, value) for name, value in response.getheaders() if name.lower() not in HOP_HEADERS]
            if moved:
                answered.append(("Set-Cookie", f"{ROUTE_COOKIE}={pod.route}; Path=/; Secure; HttpOnly"))
            streaming = response.headers.get_content_type() == "text/event-stream"
            whole = b"" if streaming else response.read()
        whole = self._rewritten(whole, response.headers.get_content_type(), fault)
        if fault is Fault.ANSWER_LOST:
            self.close_connection = True
        elif streaming:
            self._relay(response, answered, sock)
        else:
            self._answer(response.status, answered, whole)
        upstream.close()

    def _rewritten(self, body: bytes, content_type: str, fault: Fault | None) -> bytes:
        """The process's answer as the edge sends it on."""
        if self.server.table_change is not None and content_type == "application/json":
            body = _changed_table(body, self.server.table_change)
        if self.server.series_list is not None and self.path.endswith(TABLE_LIST_SUFFIX):
            body = self.server.series_list
        if fault is Fault.ANSWER_SKIPS_A_VERSION:
            body = _a_version_on(body)
        return body

    def _head(self, status: int, headers: Sequence[tuple[str, str]], *framing: tuple[str, str]) -> None:
        self.send_response_only(status)
        for name, value in [*headers, *framing]:
            self.send_header(name, value)
        self.end_headers()

    def _answer(self, status: int, headers: Sequence[tuple[str, str]], body: bytes) -> None:
        self._head(status, headers, ("Content-Length", str(len(body))))
        self.wfile.write(body)

    def _relay(
        self, response: http.client.HTTPResponse, headers: Sequence[tuple[str, str]], sock: socket.socket
    ) -> None:
        sock.settimeout(STREAM_SILENCE_SECONDS)
        self.server.stream_opened(sock)
        try:
            self._head(response.status, headers, ("Transfer-Encoding", "chunked"))
            while chunk := response.read1():
                if chunk.startswith(b"data: "):
                    fault = self.server.struck()
                    data, end, rest = chunk.removeprefix(b"data: ").partition(b"\n")
                    if self.server.table_change is not None:
                        data = _changed_table(data, self.server.table_change)
                    if fault is Fault.VIEW_SKIPS_A_VERSION:
                        data = _a_version_on(data)
                    chunk = b"data: " + data + end + rest
                else:
                    fault = None
                self.wfile.write(b"%X\r\n%s\r\n" % (len(chunk), chunk))
                if fault is Fault.STREAM_ENDS:
                    break
            self.wfile.write(b"0\r\n\r\n")
        except OSError, http.client.HTTPException:
            self.close_connection = True
        finally:
            self.server.stream_closed(sock)


@contextmanager
def two_pod_edge(processes: Sequence[SkatProcess]) -> Iterator[TwoPodEdge]:
    edge = TwoPodEdge(processes)
    serving = threading.Thread(target=edge.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    serving.start()
    try:
        yield edge
    finally:
        edge.cut_streams()
        edge.shutdown()
        edge.server_close()
        serving.join()
