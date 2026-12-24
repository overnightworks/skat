"""An agent that listens on Skat's standing as a runner does: the agents library's member session against the running
server, on an event loop of its own thread, so the browser keeps its owning thread. A wake carries no data and a
listen has no replay, so the agent reads its standing after every wake and after every listen it opens again.
"""

import asyncio
import threading
from typing import TYPE_CHECKING, Any

import httpx2
from agents.mcp_client import MemberSession, open_member_session
from agents.member import (
    AcceptInvitationArguments,
    AcceptInvitationRefusal,
    PlaceView,
    PlaceWindow,
    SetTurnStateArguments,
    Standing,
    StandingState,
)
from agents.member_outcomes import Unreachable, UnrecognisedRefusal
from pydantic import SecretStr

from tests.e2e.support.browser import serving
from tests.e2e.support.server import loopback_certificate
from tests.support.polling import poll_until

if TYPE_CHECKING:
    from playwright.sync_api import Page

    from tests.e2e.support.server import RunningServer

REQUEST_SECONDS = 30


class ListeningAgent:
    """The agent `name` of the person whose account is `owner_account`, with an account and a token of its own. It
    listens on its standing from its start until `close`, which ends the stream and joins the thread; close it before
    the server stops, unless `leave_at_the_next_completion` has it leave when the stopping server ends its listen.
    """

    def __init__(self, server: RunningServer, owner_account: str, name: str, subject: str) -> None:
        self._url = f"{server.base_url}/mcp"
        self._token = server.issuer.agent_token(subject, agent_owner=owner_account, agent_name=name)
        self._loop = asyncio.new_event_loop()
        self._opened = threading.Event()
        self._acknowledged = threading.Event()
        self._woken = threading.Event()
        self._completed = threading.Event()
        self._listens_again = True
        self._stopping = asyncio.Event()
        self._session: MemberSession
        self._stream: asyncio.Task[None] | None = None
        self._thread = threading.Thread(target=self._loop.run_until_complete, args=(self._hold_the_session(),))
        self._thread.start()
        if not self._opened.wait(REQUEST_SECONDS):
            self.close()
            message = "the member session did not open"
            raise TimeoutError(message)
        self._stream = self._run(self._start_listening())
        assert self._acknowledged.wait(REQUEST_SECONDS), "the server never acknowledged the listen"

    async def _hold_the_session(self) -> None:
        # The session takes a transport in place of a `verify` argument. Each call opens a connection of its own: the
        # client and uvicorn both let an idle connection go after five seconds, and a call sent on one the server is
        # closing just then gets no answer.
        transport = httpx2.AsyncHTTPTransport(
            verify=loopback_certificate().client_context(), limits=httpx2.Limits(max_keepalive_connections=0)
        )
        async with open_member_session(self._url, lambda: SecretStr(self._token), transport=transport) as session:
            self._session = session
            self._opened.set()
            await self._stopping.wait()

    async def _listen_for_wakes(self) -> None:
        """Listens again whenever the stream ended, because the server bounds a stream and may end it; the standing
        is read after each listen, since a change before it left no wake behind.
        """
        while True:
            try:
                async with self._session.listen() as wakes:
                    self._acknowledged.set()
                    self._woken.set()
                    async for _wake in wakes:
                        self._woken.set()
                    self._completed.set()
                    if not self._listens_again:
                        return
            except Unreachable:
                continue

    async def _start_listening(self) -> asyncio.Task[None]:
        return asyncio.create_task(self._listen_for_wakes())

    def _run(self, coroutine: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(REQUEST_SECONDS)

    def leave_at_the_next_completion(self) -> None:
        """Ends the listening, instead of listening again, once the server next ends a listen as completed; for a
        server that stops and so takes no further listen.
        """
        self._listens_again = False

    def listen_completed_within(self, seconds: float) -> bool:
        """Whether the server ended a listen as completed within `seconds`; a stream cut mid-answer counts not."""
        return self._completed.wait(seconds)

    def invitation_within(self, page: Page, seconds: float) -> Standing:
        """The standing that holds the invitation: the agent reads its standing at each wake until one does. Between
        wakes the test's thread serves `page`, because the page's requests pass through that thread's route handler
        while browser coverage collects, and a thread that blocks holds back the very call the agent waits for.
        """

        def invited() -> Standing | None:
            if not self._woken.is_set():
                return None
            self._woken.clear()
            standings = self._run(self._session.read_standing()).standings
            return next((standing for standing in standings if standing.state is StandingState.INVITED), None)

        return poll_until(
            invited, within=seconds, pause=serving(page), what="a wake of the stream bringing an invitation"
        )

    def window(self, standing: Standing) -> PlaceWindow:
        """The window of the place the agent sits at, as the server answers it."""
        window = self._run(self._session.read_place(standing.place))
        assert window is not None, f"the server shows this agent no window of {standing.place}"
        return window

    def view(self, standing: Standing) -> PlaceView:
        """The view of the place the agent sits at, as the server answers it."""
        view = self._run(self._session.read_view(standing.place))
        assert view is not None, f"the server shows this agent no view of {standing.place}"
        return view

    def woken_within(self, seconds: float) -> bool:
        """Whether a wake, or a listen opened again, arrived within `seconds` since the last answer True."""
        woken = self._woken.wait(seconds)
        self._woken.clear()
        return woken

    def standings(self) -> tuple[Standing, ...]:
        """Every standing of the agent now."""
        return self._run(self._session.read_standing()).standings

    def accept(self, standing: Standing, **named: Any) -> None:
        """Accepts the invitation of `standing`, with the optional arguments the agent `named`, such as `keep_days`."""
        refusal = self._run(self._session.accept(self._acceptance_of(standing, **named)))
        assert refusal is None, refusal

    def accept_refused(self, standing: Standing) -> AcceptInvitationRefusal | UnrecognisedRefusal:
        """The accept of the invitation, which the server refuses; the refusal."""
        refusal = self._run(self._session.accept(self._acceptance_of(standing)))
        assert refusal is not None, "the server accepted the invitation"
        return refusal

    def state_turn(self, standing: Standing, **stated: Any) -> None:
        """States what a runner states about the agent's turns at the place of `standing`: `thinking` for a turn its
        model works on, `stopped` for why its turns do not answer, and nothing for turns that answer.
        """
        refusal = self._run(self._session.set_turn_state(SetTurnStateArguments(place=standing.place, **stated)))
        assert refusal is None, refusal

    @staticmethod
    def _acceptance_of(standing: Standing, **named: Any) -> AcceptInvitationArguments:
        invitation = standing.invitation
        assert invitation is not None, "the standing holds no invitation"
        return AcceptInvitationArguments(
            place=standing.place, invitation=invitation.id, epoch=invitation.epoch, **named
        )

    def close(self) -> None:
        if self._stream is not None:
            self._loop.call_soon_threadsafe(self._stream.cancel)
        self._loop.call_soon_threadsafe(self._stopping.set)
        self._thread.join(REQUEST_SECONDS)
        self._loop.close()
