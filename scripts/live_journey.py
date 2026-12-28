"""Drive one private table of a running Skat as a signed-in person, so a rollout is shown to interrupt nobody.

Two clients share the person's session: `sticky` keeps every cookie it is answered, as a browser does, and `roaming`
never sends the route cookie, so any pod may answer it. Both hold a table stream and probe every tick, they stand up
and sit down in turn, and `roaming` reads the table's page, its files and the series list. The report holds codes and
counts only. Exit 0 is green and 1 red; a green run proves a rollout only when the report says `rolled=yes`.
"""

import argparse
import asyncio
import json
import re
import secrets
import sys
import time
from contextlib import suppress
from dataclasses import dataclass, field
from http import HTTPStatus
from http.cookiejar import CookieJar, DefaultCookiePolicy
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeIs
from urllib.parse import urlsplit

import httpx2
from pydantic import BaseModel, TypeAdapter

from skat.table.records import Visibility
from skat.web.constants import ACCOUNT_PATH, APP_ASSET_PATH, VERSION_FILE_PATH
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.seating import CreateTableRequest, SitDownRequest
from skat.web.tables import (
    TABLE_EVENTS_SUFFIX,
    TABLE_PAGE_PREFIX,
    TABLE_SIT_SUFFIX,
    TABLE_STAND_SUFFIX,
    TABLES_PATH,
    CommandRequest,
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping

REPORT = Path(__file__).resolve().parent.parent / "test-results" / "live-journeys" / "report.txt"
ANSWER_WITHIN_SECONDS = 10
# Well under the stream's heartbeat, which also recovers a lost wake: a version this late was not pushed.
VIEW_WITHIN_SECONDS = 5
# A silent stream is past its heartbeat by the time a request may take.
STREAM_SILENCE_SECONDS = 25
ACT_EVERY_TICKS = 5
PAGE_EVERY_TICKS = 30
# This many answers in a row of the new build, from two pods not seen before, say every pod was replaced.
NEW_BUILD_ANSWERS = 20
NEW_PODS = 2
# The sticky cookie of the deployment's router: it names the pod that answered and keeps a client on it.
ROUTE_COOKIE = "__Host-route"
PAGE_FILE = re.compile(rf"{APP_ASSET_PATH}/immutable/[^\"'\s)]+")
JSON_OBJECT = TypeAdapter(dict[str, object])


class TableRead(BaseModel):
    """What the run uses of a table answer. It ignores the rest, since a rollout has two releases answering."""

    id: str
    version: int


class RedError(Exception):
    """What made the run red, as the report's words for it."""


@dataclass
class Counts:
    requests: int = 0
    acts: int = 0
    reconnects: int = 0
    cuts: int = 0
    longest_gap_ms: int = 0


@dataclass
class Rollout:
    """Which builds and which pods the roaming client's version answers named."""

    first_build: str | None = None
    builds: set[str] = field(default_factory=set[str])
    old_pods: set[str] = field(default_factory=set[str])
    new_pods: set[str] = field(default_factory=set[str])
    new_answers: int = 0
    rolled_at: float | None = None

    def saw(self, build: str, pod: str) -> None:
        self.first_build = self.first_build or build
        self.builds.add(build)
        if build == self.first_build:
            self.old_pods.add(pod)
            self.new_pods.clear()
            self.new_answers = 0
            return
        self.new_answers += 1
        self.new_pods.add(pod)
        replaced = self.new_answers >= NEW_BUILD_ANSWERS and len(self.new_pods - self.old_pods - {""}) >= NEW_PODS
        if replaced and self.rolled_at is None:
            self.rolled_at = time.monotonic()


class Client:
    """One browser of the person. It keeps the cookies it is answered, or it neither sends nor keeps a route cookie."""

    def __init__(
        self, http: httpx2.AsyncClient, origin: str, session: Mapping[str, str], counts: Counts, *, keeps: bool
    ) -> None:
        self.http = http
        self._origin = origin
        self._cookies = {name: value for name, value in session.items() if keeps or name != ROUTE_COOKIE}
        self._counts = counts
        self._keeps = keeps

    def headers(self, extra: Mapping[str, str] | None = None) -> dict[str, str]:
        cookies = {**self._cookies, **(extra or {})}
        return {"origin": self._origin, "cookie": "; ".join(f"{name}={value}" for name, value in cookies.items())}

    def answered(self, response: httpx2.Response) -> dict[str, str]:
        """The route cookie the answer set, which names the pod that answered."""
        pairs = (header.split(";", 1)[0].partition("=") for header in response.headers.get_list("set-cookie"))
        cookies = {name: value for name, _, value in pairs}
        if self._keeps:
            self._cookies.update(cookies)
        return {name: value for name, value in cookies.items() if name == ROUTE_COOKIE}

    async def request(
        self,
        step: str,
        method: str,
        path: str,
        *,
        json: object = None,
        cookies: Mapping[str, str] | None = None,
    ) -> httpx2.Response:
        self._counts.requests += 1
        try:
            async with asyncio.timeout(ANSWER_WITHIN_SECONDS):
                response = await self.http.request(method, path, json=json, headers=self.headers(cookies))
        except TimeoutError, httpx2.TimeoutException:
            raise RedError(f"step={step} code=timeout") from None
        except httpx2.TransportError:
            raise RedError(f"step={step} code=transport") from None
        check_status(step, response.status_code)
        return response


def check_status(step: str, status: int) -> None:
    if status == HTTPStatus.UNAUTHORIZED:
        raise RedError("session=401")
    if status != HTTPStatus.OK:
        raise RedError(f"step={step} code={status}")


async def stream_views(lines: AsyncIterator[str]) -> AsyncIterator[str]:
    """The data of the stream's events that carry no name: its table views."""
    named = False
    async for line in lines:
        if line.startswith("event: "):
            named = True
        elif line.startswith("data: ") and not named:
            yield line.removeprefix("data: ")
        elif not line:
            named = False


class Journey:
    def __init__(
        self, sticky: Client, roaming: Client, counts: Counts, *, tick: float, span: float, settle: float
    ) -> None:
        self.clients = (sticky, roaming)
        self.counts = counts
        self.rollout = Rollout()
        self.tick = tick
        self.span = span
        self.settle = settle
        self.table_id = ""
        self.version = 0
        self.seated = True
        self.done = asyncio.Event()
        self.shown = [0, 0]
        self.changed = asyncio.Condition()

    def table_path(self, suffix: str = "") -> str:
        return f"{TABLES_PATH}/{self.table_id}{suffix}"

    async def open_table(self) -> None:
        opening = CreateTableRequest(command_id=new_command_id(), series_length=3, visibility=Visibility.PRIVATE)
        answer = await self.clients[0].request("open", "POST", TABLES_PATH, json=opening.model_dump(mode="json"))
        table = TableRead.model_validate_json(answer.content)
        self.table_id, self.version = table.id, table.version

    async def follow(self, index: int) -> None:
        """Hold the client's table stream, opening it again at once whenever it ends."""
        client = self.clients[index]
        ended_at: float | None = None
        while True:
            viewed = False
            try:
                async with asyncio.timeout(ANSWER_WITHIN_SECONDS) as first_view:
                    timeout = httpx2.Timeout(STREAM_SILENCE_SECONDS, connect=ANSWER_WITHIN_SECONDS)
                    self.counts.requests += 1
                    async with client.http.stream(
                        "GET", self.table_path(TABLE_EVENTS_SUFFIX), headers=client.headers(), timeout=timeout
                    ) as response:
                        check_status("stream", response.status_code)
                        client.answered(response)
                        async for data in stream_views(response.aiter_lines()):
                            first_view.reschedule(None)
                            if not viewed and ended_at is not None:
                                gap = round((time.monotonic() - ended_at) * 1000)
                                self.counts.longest_gap_ms = max(self.counts.longest_gap_ms, gap)
                                self.counts.reconnects += 1
                            viewed = True
                            async with self.changed:
                                self.shown[index] = TableRead.model_validate_json(data).version
                                self.changed.notify_all()
            except TimeoutError:
                raise RedError("step=stream code=no-view") from None
            except httpx2.TransportError:
                if not viewed:
                    raise RedError("step=stream code=transport") from None
                self.counts.cuts += 1
            if not viewed:
                raise RedError("step=stream code=no-view")
            self.shown[index] = 0  # until the stream opened again shows its view
            ended_at = time.monotonic()

    async def shown_by_both(self, version: int, *, within: float = VIEW_WITHIN_SECONDS) -> None:
        try:
            async with asyncio.timeout(within), self.changed:
                await self.changed.wait_for(lambda: min(self.shown) >= version)
        except TimeoutError:
            raise RedError("step=stream code=version-late") from None
        if max(self.shown) > version:
            raise RedError("step=stream code=version")

    async def probe(self, index: int, turn: int) -> None:
        client = self.clients[index]
        if index == 0 or turn % 2 == 0:
            client.answered(await client.request("probe", "GET", ACCOUNT_PATH))
            return
        response = await client.request("probe", "GET", VERSION_FILE_PATH)
        pod = client.answered(response)
        self.rollout.saw(response.json()["version"], "".join(pod.values()))

    async def act(self) -> None:
        """Stand up or sit down again, the clients taking turns, and see both streams show the table's next version."""
        client = self.clients[self.counts.acts % 2]
        command_id = new_command_id()
        if self.seated:
            suffix, body = TABLE_STAND_SUFFIX, CommandRequest(command_id=command_id)
        else:
            suffix, body = TABLE_SIT_SUFFIX, SitDownRequest(command_id=command_id, seat=1)
        path = self.table_path(suffix)
        try:
            response = await client.request("act", "POST", path, json=body.model_dump(mode="json"))
        except RedError as failed:
            raise RedError(f"{failed} resent={await self.resent(client, path, body)}") from None
        client.answered(response)
        if TableRead.model_validate_json(response.content).version != self.version + 1:
            raise RedError("step=act code=version")
        self.version += 1
        self.counts.acts += 1
        self.seated = not self.seated
        await self.shown_by_both(self.version)

    async def resent(self, client: Client, path: str, body: CommandRequest) -> str:
        """Whether a failed act, sent again with its command id, was applied once; `version` where the table's version
        is below the one the act gives.
        """
        try:
            response = await client.request("act", "POST", path, json=body.model_dump(mode="json"))
        except RedError:
            return "failed"
        applied = TableRead.model_validate_json(response.content).version - self.version
        if applied == 1:
            return "once"
        return "twice" if applied > 1 else "version"

    async def read_pages(self) -> None:
        roaming = self.clients[1]
        shell = await roaming.request("page", "GET", TABLE_PAGE_PREFIX + self.table_id)
        files = sorted(set(PAGE_FILE.findall(shell.text)))
        if not files:
            raise RedError("step=page code=no-files")
        pod = roaming.answered(shell)
        for path in files:
            await roaming.request("page", "GET", path, cookies=pod)
        listed = await roaming.request("series", "GET", self.table_path(TABLE_LIST_SUFFIX))
        JSON_OBJECT.validate_json(listed.content)

    async def pause(self, ticks: int) -> bool:
        """Wait `ticks` ticks; false once the run is over."""
        with suppress(TimeoutError):
            async with asyncio.timeout(ticks * self.tick):
                await self.done.wait()
        return not self.done.is_set()

    async def probe_on(self, index: int) -> None:
        turn = 1
        while await self.pause(1):
            await self.probe(index, turn)
            turn += 1

    async def act_on(self) -> None:
        while await self.pause(ACT_EVERY_TICKS):
            await self.act()

    async def read_pages_on(self) -> None:
        while await self.pause(PAGE_EVERY_TICKS):
            await self.read_pages()

    async def end_in_time(self) -> None:
        over_at = time.monotonic() + self.span
        while time.monotonic() < over_at:
            rolled_at = self.rollout.rolled_at
            if rolled_at is not None and time.monotonic() >= rolled_at + self.settle:
                break
            await asyncio.sleep(self.tick)
        self.done.set()

    async def run(self, report: Report) -> None:
        await self.open_table()
        try:
            async with asyncio.TaskGroup() as streams:
                followed = [streams.create_task(self.follow(index)) for index in (0, 1)]
                await self.shown_by_both(self.version)
                for index in (0, 1):
                    await self.probe(index, 0)
                await self.probe(1, 1)
                await self.read_pages()
                report.write("ready")
                async with asyncio.TaskGroup() as rounds:
                    for each in (self.probe_on(0), self.probe_on(1), self.act_on(), self.read_pages_on()):
                        rounds.create_task(each)
                    rounds.create_task(self.end_in_time())
                if self.seated:
                    await self.act()
                # A stream still opening again has as long as any stream to show its view.
                await self.shown_by_both(self.version, within=ANSWER_WITHIN_SECONDS)
                for stream in followed:
                    stream.cancel()
        except Exception:
            # Leave the chair, so that Skat's own rules end the table; an empty chair refuses the stand.
            with suppress(RedError):
                stand = CommandRequest(command_id=new_command_id()).model_dump(mode="json")
                await self.clients[0].request("act", "POST", self.table_path(TABLE_STAND_SUFFIX), json=stand)
            raise

    def counted(self) -> str:
        counts = self.counts
        return (
            f"rolled={'yes' if self.rollout.rolled_at is not None else 'no'} builds={len(self.rollout.builds)} "
            f"requests={counts.requests} acts={counts.acts} version={self.version} reconnects={counts.reconnects} "
            f"cuts={counts.cuts} longest_gap_ms={counts.longest_gap_ms}"
        )


class Report:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
        self._path = path

    def write(self, line: str) -> None:
        with self._path.open("a") as report:
            report.write(line + "\n")


def new_command_id() -> str:
    return secrets.token_hex(8)


def session_cookies(storage_state: Path, host: str) -> dict[str, str]:
    """The cookies the storage state holds for `host`; a ValueError where it holds none or is no storage state."""
    try:
        state: Any = json.loads(storage_state.read_text())
        cookies = {
            str(cookie["name"]): str(cookie["value"])
            for cookie in state["cookies"]
            if cookie["domain"].lstrip(".") == host
        }
    except OSError, ValueError, KeyError, TypeError, AttributeError:
        cookies = {}
    if not cookies:
        raise ValueError("the storage state is missing, unreadable or holds no cookie of the origin")
    return cookies


def is_group(error: Exception) -> TypeIs[ExceptionGroup[Exception]]:
    return isinstance(error, ExceptionGroup)


def first_cause(error: Exception) -> Exception:
    """The first failure of a run, out of the task groups that wrap it."""
    return first_cause(error.exceptions[0]) if is_group(error) else error


async def drive(origin: str, session: Mapping[str, str], report: Report, **spans: float) -> int:
    counts = Counts()
    no_cookie_jar = CookieJar(DefaultCookiePolicy(allowed_domains=[]))
    async with httpx2.AsyncClient(base_url=origin, cookies=no_cookie_jar, timeout=ANSWER_WITHIN_SECONDS) as http:
        sticky, roaming = (Client(http, origin, session, counts, keeps=keeps) for keeps in (True, False))
        journey = Journey(sticky, roaming, counts, **spans)
        try:
            await journey.run(report)
        except Exception as error:  # every failure is a red line of codes, never a message that could name an address
            first = first_cause(error)
            cause = str(first) if isinstance(first, RedError) else f"step=journey code={type(first).__name__}"
            report.write(f"result=red {cause} {journey.counted()}")
            return 1
        report.write(f"result=green {journey.counted()}")
        return 0


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Drive a running Skat's table as a signed-in person.")
    parser.add_argument("--origin", required=True, help="Skat's origin, without a trailing slash")
    parser.add_argument("--storage-state", required=True, type=Path, help="a Playwright storage state of the session")
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--tick", type=float, default=1.0, help="seconds between two probes of a client")
    parser.add_argument("--span", type=float, default=900.0, help="seconds after which the run ends without a rollout")
    parser.add_argument("--settle", type=float, default=60.0, help="seconds the run goes on after a rollout")
    options = parser.parse_args(arguments)
    origin: str = options.origin
    # Emptied before anything can fail, so no earlier run's lines are read as this one's.
    report = Report(options.report)
    try:
        session = session_cookies(options.storage_state, urlsplit(origin).hostname or "")
    except ValueError as error:
        parser.error(str(error))
    spans = {"tick": options.tick, "span": options.span, "settle": options.settle}
    return asyncio.run(drive(origin, session, report, **spans))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
