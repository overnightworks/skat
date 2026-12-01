"""The log lines of presence's timers: a timer's run is one try of its action for one table or one member, and the
runs of one timer for one subject that fail one after the other are a streak, written as `run_line` writes it.
"""

from enum import StrEnum
from typing import TYPE_CHECKING, Final

from logline import StepTimer

from skat.web.run_line import RUN_LOGGER, RunLine

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

EVENT: Final = "presence_timer.ended"


class PresenceTimer(StrEnum):
    """The timers of the presence: the `timer` of their log line."""

    LEASE_SETTLE = "lease_settle"
    LEASE_LAPSE = "lease_lapse"
    NEXT_DEAL = "next_deal"
    NEXT_DEAL_WRITE = "next_deal_write"
    PAUSE_SWEEP = "pause_sweep"
    ASK_SWEEP = "ask_sweep"
    ASK_PULSE = "ask_pulse"
    EMPTY_SINCE_WRITE = "empty_since_write"
    EMPTY_TABLE_END = "empty_table_end"
    EMPTY_SWEEP = "empty_sweep"
    CHAIR_RELEASE = "chair_release"
    HOLD_SWEEP = "hold_sweep"
    LEAVE_WRITE = "leave_write"
    HOLD_CLEAR = "hold_clear"
    END_ANSWER_LAPSE = "end_answer_lapse"


class TimerRun:
    """One try of a timer's action, which starts when it is made and ends with `succeeded` or `failed`."""

    def __init__(self, line: RunLine, step: StepTimer, settled: Callable[[], None]) -> None:
        self._line = line
        self._step = step
        self._settled = settled

    def succeeded(self, counts: Mapping[str, int] | None = None) -> None:
        """End the run as succeeded; it writes its line only when it did work, which `counts` names."""
        self._line.written(self._step, counts or {}, failed=False)
        self._settled()

    def failed(self, failure: Exception) -> None:
        """End the run as failed, naming only the failure's type: its message may carry an account id."""
        self._line.written(self._step, {}, failed=True, failure=failure)
        self._settled()


class TimerRuns:
    """The streaks of the presence's timers, one per timer and subject (a table, or a table and a member)."""

    def __init__(self) -> None:
        self._lines: dict[tuple[str, ...], RunLine] = {}

    def start(self, timer: PresenceTimer, *subject: str, table_id: str | None = None) -> TimerRun:
        """A run of `timer` for the subject. The line names the table and never a member, whose id a failure's own
        message may carry.
        """
        key = (timer, *subject)
        line = self._lines.setdefault(key, RunLine())
        step = StepTimer(EVENT, RUN_LOGGER)
        step.add(timer=timer)
        if table_id is not None:
            step.add(table_id=table_id)
        return TimerRun(line, step, lambda: self._forget_unless_failing(key, line))

    def _forget_unless_failing(self, key: tuple[str, ...], line: RunLine) -> None:
        if not line.failed_run_count:
            self._lines.pop(key, None)
