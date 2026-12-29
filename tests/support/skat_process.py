import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import httpx2
from logline.testing import LogStream

from skat.web.constants import HEALTH_PATH
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.polling import first_within, poll_until
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
    from typing import IO

    from logline.testing import LogLine

    from skat.web.presence_timers import PresenceTimers

REPOSITORY = Path(__file__).parents[2]
# The source tree of this checkout's release; a process of another release runs on a copy that ships other migrations.
CHECKOUT_SOURCE = REPOSITORY / "src"
LOOPBACK = "127.0.0.1"
START_DEADLINE_SECONDS = 60
STOP_DEADLINE_SECONDS = 30
MIGRATE_DEADLINE_SECONDS = 60
REQUEST_TIMEOUT_SECONDS = 10
LOG_DEADLINE_SECONDS = 10
# How much of a process's log an error of a lost connection carries: enough for a traceback.
NOTED_LOG_LINES = 50
# What `skat serve` runs, on the tests' page build instead of the frontend's, its issuer's discovery answered by a
# fake for the issuer the environment names.
SERVE = (
    "import os, sys; from pathlib import Path; from skat.host.main import main; "
    "from tests.support.skat_issuer import discovery_calls; "
    "main(['serve'], build_directory=Path(sys.argv[1]), issuer_calls=discovery_calls(os.environ['SKAT_OIDC_ISSUER']))"
)
# SERVE with the presence's timers a test names. It stays a separate text because a pod of another
# release does not accept `presence_timers` and must keep running SERVE; this one's release must.
SERVE_WITH_TIMERS = (
    "import datetime, os, sys; from pathlib import Path; from skat.host.main import main; "
    "from skat.web.presence_timers import PresenceTimers; from tests.support.skat_issuer import discovery_calls; "
    "main(['serve'], build_directory=Path(sys.argv[1]), presence_timers={timers!r}, "
    "issuer_calls=discovery_calls(os.environ['SKAT_OIDC_ISSUER']))"
)
MIGRATE = "from skat.host.main import main; main(['migrate'])"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind((LOOPBACK, 0))
        return int(probe.getsockname()[1])


def _process_environment(environment: Mapping[str, str], source: Path) -> dict[str, str]:
    return {"PATH": os.environ["PATH"], "PYTHONPATH": str(source), **environment}


def migrate_as_release(environment: Mapping[str, str], source: Path) -> str:
    """Runs `skat migrate` of the release whose source tree is `source`, as a rollout's migration step does, and
    returns what it logged.
    """
    # Coverage's subprocess patch hands a child its settings in this variable; without it the floor counts none of
    # the lines a migration runs. A `skat serve` ends by a signal and saves no measurement, so it gets none.
    measurement = {name: value for name, value in os.environ.items() if name == "COVERAGE_PROCESS_CONFIG"}
    finished = subprocess.run(  # noqa: S603 - the interpreter and the fixed program text are the test's own
        [sys.executable, "-c", MIGRATE],
        env={**_process_environment(environment, source), **measurement},
        cwd=REPOSITORY,
        capture_output=True,
        text=True,
        timeout=MIGRATE_DEADLINE_SECONDS,
        check=False,
    )
    assert finished.returncode == 0, f"skat migrate failed:\n{finished.stdout}{finished.stderr}"
    return finished.stdout


def spawned_interpreter(
    arguments: Sequence[str], *, environment: Mapping[str, str], output: int | IO[bytes]
) -> subprocess.Popen[bytes]:
    """The interpreter running the tests, started on `arguments` in the repository, both its streams in `output`."""
    return subprocess.Popen(  # noqa: S603 - the interpreter running the tests with a test's own arguments
        [sys.executable, *arguments], env=environment, cwd=REPOSITORY, stdout=output, stderr=subprocess.STDOUT
    )


def _arriving_by(deadline: float, events: Iterator[str]) -> Iterator[str]:
    for event in events:
        assert time.monotonic() <= deadline, "an event arrived after the stream's deadline"
        yield event


def event_data(lines: Iterable[str], name: str | None = None) -> Iterator[str]:
    """The data of the events of a stream that carry `name`, None for those that carry none, one per event."""
    named = None
    for line in lines:
        if line.startswith("event: "):
            named = line.removeprefix("event: ")
        elif line.startswith("data: ") and named == name:
            yield line.removeprefix("data: ")
        elif not line:
            named = None


class SkatProcess:
    """One `skat serve` process on a loopback port, reached with the Host header of Skat's public origin.

    It runs the release whose source tree is `source`, this checkout's unless another is given. Its settings come
    from `environment`; `start` waits until the process answers its readiness probe and `stop` ends it with SIGTERM,
    as an orchestrator does. It runs the presence's production timers unless `presence_timers` names others.
    """

    def __init__(
        self,
        environment: Mapping[str, str],
        log: Path,
        source: Path = CHECKOUT_SOURCE,
        presence_timers: PresenceTimers | None = None,
        build_directory: Path = FIXTURE_DIRECTORY,
    ) -> None:
        # Read at every start, so a test starts a stopped process again as the next release.
        self.build_directory = build_directory
        self._program = SERVE if presence_timers is None else SERVE_WITH_TIMERS.format(timers=presence_timers)
        self.port = free_port()
        self._environment = {
            **_process_environment(environment, source),
            "SKAT_HOST": LOOPBACK,
            "SKAT_PORT": str(self.port),
        }
        self._log_path = log
        self._log: IO[bytes] | None = None
        self._process: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        self._log = self._log_path.open("ab")
        self._process = spawned_interpreter(
            ["-c", self._program, str(self.build_directory)], environment=self._environment, output=self._log
        )
        process = self._process

        def ready() -> bool:
            assert process.poll() is None, f"skat serve exited early:\n{self.output()}"
            return self._answers_readiness()

        assert first_within(ready, within=START_DEADLINE_SECONDS), f"skat serve was not ready in time:\n{self.output()}"

    def stop(self) -> int:
        """Sends SIGTERM and returns the exit status once the process has ended."""
        assert self._process is not None
        self._process.send_signal(signal.SIGTERM)
        status = self._process.wait(timeout=STOP_DEADLINE_SECONDS)
        self._close_log()
        return status

    def kill(self) -> None:
        """Ends the process at once, for a test's teardown; a process that has ended is left as it is."""
        if self._process is not None and self._process.poll() is None:
            self._process.kill()
            self._process.wait()
        self._close_log()

    def request(self, method: str, path: str, *, json: object = None, **headers: str) -> httpx2.Response:
        with self._noting_the_process_on_transport_errors():
            return httpx2.request(
                method,
                f"http://{LOOPBACK}:{self.port}{path}",
                headers=self._headers(headers),
                json=json,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )

    @contextmanager
    def event_stream(self, path: str, *, within_seconds: float, **headers: str) -> Iterator[Iterator[str]]:
        """The data of the unnamed events of a stream, each of which must have arrived within `within_seconds` of the
        stream's opening, whatever happened between two reads, or reading it fails.
        """
        timeout = httpx2.Timeout(within_seconds, connect=REQUEST_TIMEOUT_SECONDS)
        url = f"http://{LOOPBACK}:{self.port}{path}"
        with (
            self._noting_the_process_on_transport_errors(),
            httpx2.stream("GET", url, headers=self._headers(headers), timeout=timeout) as response,
        ):
            opened = time.monotonic()
            assert response.status_code == httpx2.codes.OK
            yield _arriving_by(opened + within_seconds, event_data(response.iter_lines()))

    @contextmanager
    def _noting_the_process_on_transport_errors(self) -> Iterator[None]:
        """Adds to a transport error what has become of the process and what it last logged, which the error alone
        does not tell; the error is raised as it is.
        """
        try:
            yield
        except httpx2.TransportError as error:
            assert self._process is not None
            status = self._process.poll()
            state = "still runs" if status is None else f"ended with exit status {status}"
            log_end = "\n".join(self.output().splitlines()[-NOTED_LOG_LINES:])
            error.add_note(f"skat serve on port {self.port} {state}. The end of its log:\n{log_end}")
            raise

    @staticmethod
    def _headers(headers: Mapping[str, str]) -> dict[str, str]:
        return {"host": TEST_PUBLIC_ORIGIN.removeprefix("https://"), **headers}

    def output(self) -> str:
        return self._log_path.read_text(errors="replace")

    def lines(self) -> list[LogLine]:
        """The JSON lines that the process has completely written so far; a half-written last line is not yet a line."""
        written = self.output()
        complete = written[: written.rfind("\n") + 1]
        return LogStream(complete, strict=False).all()

    def log_lines(self, event: str) -> list[LogLine]:
        """The completely written JSON lines of this event."""
        return [line for line in self.lines() if line.get("event") == event]

    def log_lines_within(self, event: str, *, matching: Callable[[LogLine], bool] = bool) -> list[LogLine]:
        """The JSON lines of this event that satisfy `matching`, once the process has written at least one; the test
        fails when none is written within `LOG_DEADLINE_SECONDS`.
        """
        return poll_until(
            lambda: [line for line in self.log_lines(event) if matching(line)],
            within=LOG_DEADLINE_SECONDS,
            what=f"the process to log {event}",
        )

    def becomes_unready_within(self, seconds: float) -> bool:
        """Whether the readiness probe turns unready within `seconds`."""
        return first_within(lambda: not self._answers_readiness(), within=seconds) is not None

    def stays_ready_for(self, seconds: float) -> bool:
        """Whether every readiness probe within `seconds` is answered ready."""
        return not self.becomes_unready_within(seconds)

    def _answers_readiness(self) -> bool:
        try:
            return self.request("GET", HEALTH_PATH).status_code == httpx2.codes.OK
        except httpx2.TransportError:
            return False

    def _close_log(self) -> None:
        if self._log is not None:
            self._log.close()
            self._log = None
