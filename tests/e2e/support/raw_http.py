import http.client
import json
import ssl
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from tests.support.signed_in import cookie_header, new_account, seed_member

if TYPE_CHECKING:
    from tests.e2e.support.server import RunningServer
    from tests.support.signed_in import SeededMember


READ_BYTES = 65536


class TableViews:
    """A scene of a table opened through the API whose seats each hold a session; each scene sets its own `sessions`
    and `api_path`.
    """

    sessions: dict[int, RawSession]
    api_path: str

    def view(self, seat: int) -> dict[str, Any]:
        """The table as the server answers the seat."""
        return json.loads(self.sessions[seat].get(self.api_path))


def self_signed_tolerant_context() -> ssl.SSLContext:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


class RawSession:
    """One signed-in member's raw HTTP traffic with a running Skat; every body that came back is kept as text."""

    def __init__(self, server: RunningServer, member: SeededMember) -> None:
        parts = urlsplit(server.base_url)
        self._host, self._port = parts.hostname or "", parts.port
        self._origin = server.base_url
        self._cookie = cookie_header(member.set_cookie_headers)
        self.member = member
        self.bodies: list[str] = []

    def _connect(self) -> http.client.HTTPSConnection:
        return http.client.HTTPSConnection(self._host, self._port, context=self_signed_tolerant_context())

    def _headers(self) -> dict[str, str]:
        return {"cookie": self._cookie, "origin": self._origin, "accept": "application/json"}

    def get(self, path: str) -> str:
        return self._answer("GET", path, None)

    def post(self, path: str, body: dict[str, object]) -> str:
        return self._answer("POST", path, json.dumps(body))

    def _answer(self, method: str, path: str, body: str | None) -> str:
        connection = self._connect()
        headers = self._headers() if body is None else {**self._headers(), "content-type": "application/json"}
        connection.request(method, path, body=body, headers=headers)
        text = connection.getresponse().read().decode()
        connection.close()
        self.bodies.append(text)
        return text

    def open_stream(self, path: str) -> RawStream:
        connection = self._connect()
        connection.request("GET", path, headers=self._headers())
        return RawStream(connection)

    def first_stream_message(self, path: str) -> None:
        """Open the event stream, keep its first message and close it."""
        connection = self._connect()
        connection.request("GET", path, headers=self._headers())
        response = connection.getresponse()
        self.bodies.append(response.readline().decode())
        connection.close()


class RawStream:
    """One member's open event stream, read as raw bytes over the real TLS connection; closing it ends the viewer."""

    def __init__(self, connection: http.client.HTTPSConnection) -> None:
        self._connection = connection
        self._response = connection.getresponse()

    def first_message(self) -> str:
        """The first line the server sent; it is the view the stream opens with."""
        return self._response.readline().decode()

    def ends_within(self, seconds: float) -> bool:
        """Whether the server ended the stream before the deadline, whatever it still sent until then."""
        deadline = time.monotonic() + seconds
        while (remaining := deadline - time.monotonic()) > 0:
            self._connection.sock.settimeout(remaining)
            try:
                if not self._response.read1(READ_BYTES):
                    return True
            except TimeoutError:
                return False
        return False

    def close(self) -> None:
        self._connection.close()


def signed_in(server: RunningServer) -> RawSession:
    member = seed_member(server.stores, server.config, account=new_account(server.stores, server.config))
    return RawSession(server, member)
