import asyncio
import threading

import pytest
from structlog.testing import capture_logs

from skat.store import migrate as migrate_module
from skat.store.migrate import (
    READINESS_PATIENCE_SECONDS,
    READINESS_REUSE_SECONDS,
    DatabaseHealth,
    ReadinessProbe,
)

pytestmark = pytest.mark.integration

READY = DatabaseHealth(serves_queries=True, revision_served=True)
UNREACHABLE = DatabaseHealth(serves_queries=False, revision_served=False)
REVISION_NOT_SERVED = DatabaseHealth(serves_queries=True, revision_served=False)
BURST_SIZE = 50
STALL_GUARD_SECONDS = 10


class ProbeBrokeError(Exception):
    pass


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    # a clock reading of this test's own fake
    def __call__(self) -> float:
        return self.now


class ScriptedDatabase:
    """Stands in for the probe against a database whose health, speed and failure the test sets."""

    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock
        self.health = READY
        self.probes_started = 0
        self.seconds_per_probe = 0.0
        self.stalled = False
        self.fails = False
        self.released = threading.Event()

    def probe(self) -> DatabaseHealth:
        self.probes_started += 1
        if self.stalled:
            self.released.wait(timeout=STALL_GUARD_SECONDS)
        if self.fails:
            raise ProbeBrokeError
        self._clock.now += self.seconds_per_probe
        return self.health


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def database(clock) -> ScriptedDatabase:
    return ScriptedDatabase(clock)


@pytest.fixture
def readiness(database, clock) -> ReadinessProbe:
    return ReadinessProbe(database.probe, clock=clock)


async def burst(readiness: ReadinessProbe) -> list[bool]:
    return await asyncio.gather(*(readiness() for _ in range(BURST_SIZE)))


class TestReadinessProbe:
    def test_a_burst_of_asks_is_answered_by_one_probe(self, readiness, database):
        verdicts = asyncio.run(burst(readiness))

        assert (verdicts, database.probes_started) == ([True] * BURST_SIZE, 1)

    def test_a_burst_during_a_probe_gets_that_probes_verdict(self, readiness, database):
        database.health = UNREACHABLE

        assert asyncio.run(burst(readiness)) == [False] * BURST_SIZE

    def test_a_second_ask_within_the_reuse_time_costs_no_probe(self, readiness, database, clock):
        asyncio.run(readiness())
        clock.now += READINESS_REUSE_SECONDS / 4
        asyncio.run(readiness())

        assert database.probes_started == 1

    def test_the_reuse_time_runs_from_the_start_of_the_probe(self, readiness, database, clock):
        database.seconds_per_probe = READINESS_REUSE_SECONDS * 0.4
        asyncio.run(readiness())
        clock.now = READINESS_REUSE_SECONDS * 0.6
        asyncio.run(readiness())

        assert database.probes_started == 2

    @pytest.mark.parametrize("health", [UNREACHABLE, REVISION_NOT_SERVED], ids=["unreachable", "revision-not-served"])
    def test_the_verdict_turns_unready_and_ready_again_after_the_reuse_time(self, readiness, database, clock, health):
        before = asyncio.run(readiness())
        database.health = health
        clock.now += READINESS_REUSE_SECONDS
        stopped = asyncio.run(readiness())
        database.health = READY
        clock.now += READINESS_REUSE_SECONDS
        recovered = asyncio.run(readiness())

        assert (before, stopped, recovered) == (True, False, True)

    def test_a_ready_verdict_leaves_room_for_the_patience_within_the_reuse_time(self, readiness, database, clock):
        asyncio.run(readiness())
        database.health = UNREACHABLE
        clock.now += READINESS_REUSE_SECONDS - READINESS_PATIENCE_SECONDS

        assert asyncio.run(readiness()) is False

    def test_a_stalled_probe_reads_unready_once_the_patience_is_up_without_a_second_probe(
        self, readiness, database, clock, monkeypatch
    ):
        monkeypatch.setattr(migrate_module, "READINESS_PATIENCE_SECONDS", 0.05)
        asyncio.run(readiness())
        database.stalled = True
        clock.now += READINESS_REUSE_SECONDS

        async def burst_into_the_stall() -> list[bool]:
            try:
                return await asyncio.wait_for(burst(readiness), timeout=STALL_GUARD_SECONDS)
            finally:
                database.released.set()

        assert (asyncio.run(burst_into_the_stall()), database.probes_started) == ([False] * BURST_SIZE, 2)

    def test_asks_that_wait_on_a_probe_that_raised_get_its_error_and_the_next_ask_probes_again(
        self, readiness, database
    ):
        database.fails = True

        async def burst_then_recover() -> tuple[list[object], bool]:
            raised = await asyncio.gather(*(readiness() for _ in range(BURST_SIZE)), return_exceptions=True)
            database.fails = False
            return raised, await readiness()

        raised, recovered = asyncio.run(burst_then_recover())

        assert (set(map(type, raised)), recovered, database.probes_started) == ({ProbeBrokeError}, True, 2)


class TestReadinessLogging:
    def test_a_changed_verdict_is_logged_once_with_its_cause(self, readiness, database, clock):
        asyncio.run(readiness())
        database.health = REVISION_NOT_SERVED
        clock.now += READINESS_REUSE_SECONDS

        with capture_logs() as logs:
            asyncio.run(burst(readiness))

        assert [(entry["event"], entry["was"], entry["now"]) for entry in logs] == [
            ("database_readiness.changed", "ready", "revision_not_served")
        ]

    def test_a_steady_verdict_logs_nothing(self, readiness, clock):
        with capture_logs() as logs:
            for _ in range(3):
                asyncio.run(readiness())
                clock.now += READINESS_REUSE_SECONDS

        assert logs == []

    def test_a_verdict_that_stays_unready_is_logged_only_when_it_first_turned(self, readiness, database, clock):
        database.health = UNREACHABLE

        with capture_logs() as logs:
            for _ in range(3):
                asyncio.run(readiness())
                clock.now += READINESS_REUSE_SECONDS

        assert [(entry["was"], entry["now"]) for entry in logs] == [("ready", "unreachable")]

    def test_a_database_slower_than_the_patience_but_reachable_logs_one_slow_verdict_and_answers_unready(
        self, readiness, database, clock
    ):
        database.seconds_per_probe = READINESS_PATIENCE_SECONDS * 1.2

        with capture_logs() as logs:
            answers = []
            for _ in range(4):
                answers.append(asyncio.run(readiness()))
                clock.now += READINESS_REUSE_SECONDS

        assert (answers, [(entry["was"], entry["now"]) for entry in logs]) == ([False] * 4, [("ready", "slow")])

    def test_a_stalled_probe_logs_the_verdict_it_reads_and_its_recovery_once_each(
        self, readiness, database, clock, monkeypatch
    ):
        monkeypatch.setattr(migrate_module, "READINESS_PATIENCE_SECONDS", 0.05)
        asyncio.run(readiness())
        database.stalled = True
        clock.now += READINESS_REUSE_SECONDS

        async def stall_then_recover() -> None:
            await asyncio.wait_for(burst(readiness), timeout=STALL_GUARD_SECONDS)
            database.released.set()
            await asyncio.gather(*(task for task in asyncio.all_tasks() if task is not asyncio.current_task()))

        with capture_logs() as logs:
            asyncio.run(stall_then_recover())

        assert [(entry["was"], entry["now"]) for entry in logs] == [("ready", "slow"), ("slow", "ready")]

    @pytest.mark.parametrize(
        ("health", "cause"),
        [(UNREACHABLE, "unreachable"), (REVISION_NOT_SERVED, "revision_not_served")],
        ids=["unreachable", "revision-not-served"],
    )
    def test_a_stalled_probe_after_an_unready_verdict_logs_nothing_more_and_answers_unready(
        self, readiness, database, clock, monkeypatch, health, cause
    ):
        monkeypatch.setattr(migrate_module, "READINESS_PATIENCE_SECONDS", 0.05)
        database.health = health

        async def stall_after_the_unready_verdict() -> list[bool]:
            answers = [await readiness()]
            database.stalled = True
            clock.now += READINESS_REUSE_SECONDS
            answers += await asyncio.wait_for(burst(readiness), timeout=STALL_GUARD_SECONDS)
            database.released.set()
            await asyncio.gather(*(task for task in asyncio.all_tasks() if task is not asyncio.current_task()))
            return answers

        with capture_logs() as logs:
            answers = asyncio.run(stall_after_the_unready_verdict())

        assert (answers, [(entry["was"], entry["now"]) for entry in logs]) == (
            [False] * (BURST_SIZE + 1),
            [("ready", cause)],
        )
