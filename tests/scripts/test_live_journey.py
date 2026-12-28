"""The live journey driven against two real processes behind an edge, as a rollout replaces them and as it breaks."""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest

from scripts.live_journey import ROUTE_COOKIE
from skat.web.constants import ACCOUNT_PATH, LOGOUT_PATH
from skat.web.tables import TABLE_EVENTS_SUFFIX, TABLE_STAND_SUFFIX
from tests.support.page_build import IMMUTABLE_FILE, fixture_build_of_release
from tests.support.pods import running_pods
from tests.support.polling import poll_until
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.skat_process import CHECKOUT_SOURCE, LOOPBACK, REPOSITORY, spawned_interpreter
from tests.support.two_pod_edge import Fault, two_pod_edge

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from tests.support.pods import Pods
    from tests.support.two_pod_edge import TwoPodEdge

pytestmark = pytest.mark.integration

# Short enough to run in seconds. At this tick a run asks more in a minute than one address's request limit allows, so
# only the run's length keeps it under; the longest, with one pod replaced, must still fit the replacement in its span.
TICK_SECONDS = 0.2
SETTLE_SECONDS = 1
# What a loaded runner may take for a whole run.
RUN_WITHIN_SECONDS = 120
SCRIPT = REPOSITORY / "scripts" / "live_journey.py"


# What a report's line may say beside "ready", word by word, which no table id, address or cookie fits.
REPORTED = re.compile(
    r"result=(green|red)|rolled=(yes|no)|(step|resent)=[a-z]+|code=([0-9]+|[a-z-]+|[A-Za-z]+Error)|session=401"
    r"|(builds|requests|acts|version|reconnects|cuts|longest_gap_ms)=[0-9]+"
)


def storage_state(path: Path, cookie_header: str) -> Path:
    name, _, value = cookie_header.partition("=")
    # Platform writes every cookie of the app host, so the route cookie of the sign-in's pod is among them.
    held = {name: value, ROUTE_COOKIE: "sign-in-pod"}
    cookies = [{"name": name, "value": value, "domain": LOOPBACK} for name, value in held.items()]
    path.write_text(json.dumps({"cookies": cookies, "origins": []}))
    return path


class RunningJourney:
    def __init__(self, directory: Path, origin: str, state: Path, span: float, tick: float = TICK_SECONDS) -> None:
        self._report = directory / "report.txt"
        arguments = {
            "--origin": origin,
            "--storage-state": state,
            "--report": self._report,
            "--tick": tick,
            "--span": span,
            "--settle": SETTLE_SECONDS,
        }
        self.process = spawned_interpreter(
            [str(SCRIPT), *(str(part) for pair in arguments.items() for part in pair)],
            environment={"PATH": os.environ["PATH"], "PYTHONPATH": str(CHECKOUT_SOURCE)},
            output=subprocess.PIPE,
        )

    def lines(self) -> list[str]:
        return self._report.read_text().splitlines() if self._report.exists() else []

    def ready(self) -> None:
        def reported() -> bool:
            assert self.process.poll() is None, self.lines()
            return "ready" in self.lines()

        poll_until(reported, within=RUN_WITHIN_SECONDS, what="the journey to be ready")

    def ended(self) -> tuple[int, str]:
        """The exit status and the report's last line; every line of the report holds codes and counts only."""
        output, _ = self.process.communicate(timeout=RUN_WITHIN_SECONDS)
        assert output == b""
        for line in self.lines():
            assert line == "ready" or all(REPORTED.fullmatch(word) for word in line.split()), line
        return self.process.returncode, self.lines()[-1]


@dataclass
class Drive:
    pods: Pods
    edge: TwoPodEdge
    directory: Path
    cookie: str
    next_release: Path
    journeys: list[RunningJourney]

    def launch(self, span: float, tick: float = TICK_SECONDS) -> RunningJourney:
        state = storage_state(self.directory / "state.json", self.cookie)
        journey = RunningJourney(self.directory, self.edge.origin, state, span, tick)
        self.journeys.append(journey)
        return journey

    def start(self, span: float, tick: float = TICK_SECONDS) -> RunningJourney:
        journey = self.launch(span, tick)
        journey.ready()
        return journey

    def replace(self, index: int) -> None:
        """Roll the pod: out of the edge, stopped, and started again as the next release."""
        process = (self.pods.first, self.pods.second)[index]
        self.edge.take_out(index)
        process.stop()
        process.build_directory = self.next_release
        process.start()
        self.edge.put_back(index)


@pytest.fixture
def drive(postgres_template: str, tmp_path: Path) -> Iterator[Drive]:
    build = fixture_build_of_release(tmp_path, "first")
    with running_pods(postgres_template, tmp_path, build_directory=build) as pods:
        cookie, _ = pods.seeded_cookie()
        with two_pod_edge((pods.first, pods.second)) as edge:
            running = Drive(pods, edge, tmp_path, cookie, fixture_build_of_release(tmp_path, "next"), [])
            try:
                yield running
            finally:
                for journey in running.journeys:
                    journey.process.kill()
                    journey.process.wait()


def counted(line: str) -> dict[str, str]:
    return dict(word.split("=", 1) for word in line.split())


def test_a_run_through_the_replacement_of_both_pods_is_green_and_says_rolled(drive):
    # The run ends a settle after the rollout, long before its span.
    journey = drive.start(span=90)

    drive.replace(0)
    drive.replace(1)
    status, line = journey.ended()

    result = counted(line)
    assert (status, result["result"], result["rolled"]) == (0, "green", "yes"), line
    assert int(result["reconnects"]) >= 1
    assert int(result["version"]) == 1 + int(result["acts"])


@pytest.mark.parametrize(
    ("replaced", "builds", "span"),
    [pytest.param((), "1", 4, id="no-pod-replaced"), pytest.param((0,), "2", 30, id="one-pod-replaced")],
)
def test_a_run_without_the_replacement_of_both_pods_is_green_and_says_not_rolled(drive, replaced, builds, span):
    journey = drive.start(span=span)

    for index in replaced:
        drive.replace(index)
    status, line = journey.ended()

    result = counted(line)
    assert (status, result["result"], result["rolled"], result["builds"]) == (0, "green", "no", builds), line
    assert int(result["version"]) == 1 + int(result["acts"]) > 1
    # The client without the route cookie sends none, the sign-in's included, so both pods answer it.
    assert set(drive.edge.unrouted) == {0, 1}


def a_bad_gateway_on_a_probe(drive: Drive) -> None:
    drive.edge.arrange(Fault.BAD_GATEWAY, ACCOUNT_PATH)


def an_acts_answer_lost(drive: Drive) -> None:
    drive.edge.arrange(Fault.ANSWER_LOST, TABLE_STAND_SUFFIX)


def streams_that_cannot_reopen(drive: Drive) -> None:
    drive.edge.arrange(Fault.BAD_GATEWAY, TABLE_EVENTS_SUFFIX, once=False)
    drive.edge.cut_streams()


def a_page_file_refused(drive: Drive) -> None:
    drive.edge.arrange(Fault.BAD_GATEWAY, IMMUTABLE_FILE)


def an_acts_answer_a_version_on(drive: Drive) -> None:
    drive.edge.arrange(Fault.ANSWER_SKIPS_A_VERSION, TABLE_STAND_SUFFIX)


def a_view_a_version_on(drive: Drive) -> None:
    drive.edge.arrange(Fault.VIEW_SKIPS_A_VERSION, TABLE_STAND_SUFFIX)


def an_ended_session(drive: Drive) -> None:
    ended = drive.pods.first.request(
        "POST",
        LOGOUT_PATH,
        cookie=drive.cookie,
        origin=TEST_PUBLIC_ORIGIN,
        **{"content-type": "application/x-www-form-urlencoded"},
    )
    assert ended.status_code == 200


@pytest.mark.parametrize(
    ("broken_by", "cause"),
    [
        pytest.param(a_bad_gateway_on_a_probe, "result=red step=probe code=502 ", id="502-on-a-probe"),
        pytest.param(
            an_acts_answer_lost, "result=red step=act code=transport resent=once ", id="answer-lost-applied-once"
        ),
        pytest.param(streams_that_cannot_reopen, "result=red step=stream code=502 ", id="stream-cannot-reopen"),
        pytest.param(an_ended_session, "result=red session=401 ", id="session-ended"),
        pytest.param(a_page_file_refused, "result=red step=page code=502 ", id="page-file-refused"),
        pytest.param(an_acts_answer_a_version_on, "result=red step=act code=version ", id="act-skips-a-version"),
        pytest.param(a_view_a_version_on, "result=red step=stream code=version ", id="view-skips-a-version"),
    ],
)
def test_a_broken_moment_turns_the_run_red_and_names_it(drive, broken_by: Callable[[Drive], None], cause):
    journey = drive.start(span=60)

    broken_by(drive)
    status, line = journey.ended()

    assert (status, line[: len(cause)]) == (1, cause)


def test_a_stream_that_shows_no_view_again_after_the_last_act_turns_the_run_red(drive):
    # A span of nothing leaves one act, the stand that ends the run.
    drive.edge.arrange(Fault.STREAM_ENDS, TABLE_STAND_SUFFIX)

    status, line = drive.launch(span=0).ended()

    result = counted(line)
    assert (status, result["result"], result["step"]) == (1, "red", "stream"), line


def test_a_stream_that_ends_between_the_last_act_and_the_runs_end_turns_the_run_red(drive):
    # A span of nine ticks holds one stand, after five, and ends before the sit that would follow five ticks later.
    tick = 1.0  # a loaded runner then has seconds for the stand before the span is over
    journey = drive.start(span=9 * tick, tick=tick)
    # Both streams have been sent the table they opened on and the stand's.
    poll_until(lambda: drive.edge.views == 4, within=RUN_WITHIN_SECONDS, what="both streams to be sent the stand")

    drive.edge.arrange(Fault.STREAMS_CUT, ACCOUNT_PATH)
    status, line = journey.ended()

    result = counted(line)
    assert (status, result["result"], result["step"], result["acts"]) == (1, "red", "stream", "1"), line


def every_table(change: Callable[[dict[str, Any]], object]) -> Callable[[TwoPodEdge], None]:
    def arrange(edge: TwoPodEdge) -> None:
        edge.table_change = change

    return arrange


def every_series_list(answer: bytes) -> Callable[[TwoPodEdge], None]:
    def arrange(edge: TwoPodEdge) -> None:
        edge.series_list = answer

    return arrange


GREEN = (0, "result=green ")
UNREADABLE = (1, "result=red step=journey code=ValidationError ")


@pytest.mark.parametrize(
    ("answered", "ended"),
    [
        pytest.param(every_table(lambda table: table.pop("offers")), GREEN, id="a-field-less-is-green"),
        pytest.param(every_table(lambda table: table.update(newer=[])), GREEN, id="a-field-more-is-green"),
        pytest.param(every_table(lambda table: table.pop("version")), UNREADABLE, id="no-version-is-red"),
        pytest.param(every_table(lambda table: table.pop("id")), UNREADABLE, id="no-id-is-red"),
        pytest.param(every_series_list(b"{}"), GREEN, id="another-series-list-is-green"),
        pytest.param(every_series_list(b"[]"), UNREADABLE, id="a-series-list-that-is-no-object-is-red"),
    ],
)
def test_a_server_of_another_release_is_read_by_what_the_run_uses_of_its_answers(
    drive, answered: Callable[[TwoPodEdge], None], ended: tuple[int, str]
):
    answered(drive.edge)

    # A span of nothing still opens the table, follows both streams, reads the pages and makes one act.
    status, line = drive.launch(span=0).ended()

    expected_status, opening = ended
    assert (status, line[: len(opening)]) == (expected_status, opening), line


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(None, id="missing"),
        pytest.param("not json", id="not-json"),
        pytest.param('{"origins": []}', id="no-cookies-key"),
        pytest.param('{"cookies": [{"name": "a", "value": "b", "domain": "elsewhere"}]}', id="no-cookie-of-the-origin"),
    ],
)
def test_without_a_usable_storage_state_the_run_fails_and_sends_no_request(tmp_path: Path, content: str | None):
    state = tmp_path / "state.json"
    if content is not None:
        state.write_text(content)
    # A run before this one left its report.
    (tmp_path / "report.txt").write_text("ready\nresult=green rolled=yes\n")

    with two_pod_edge(()) as edge:
        journey = RunningJourney(tmp_path, edge.origin, state, span=1)
        printed, _ = journey.process.communicate(timeout=RUN_WITHIN_SECONDS)
    output = printed.decode()

    assert (journey.process.returncode, edge.requests, journey.lines()) == (2, 0, [])
    assert edge.origin not in output
    assert str(state) not in output
