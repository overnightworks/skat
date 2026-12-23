"""The log line of a background run: one line for a run that did work, for the first run of a streak that failed and for
the run that ends the streak, and none for a run that found nothing to do.
"""

import logging
from enum import StrEnum
from typing import TYPE_CHECKING

from logline import FailedRuns

if TYPE_CHECKING:
    from collections.abc import Mapping

    from logline import StepTimer

RUN_LOGGER = logging.getLogger(__name__)
"""The logger of every run line; a run's `StepTimer` names its event at its own call and takes this logger."""


class RunFailure(StrEnum):
    """Why a run failed: the one set of `reason`s of a run's log line."""

    STEP_FAILED = "step_failed"


class RunLine:
    """Writes the lines of the runs of one background job; its `FailedRuns` keeps the streak of failed runs."""

    def __init__(self) -> None:
        self._failed_runs = FailedRuns()

    @property
    def failing(self) -> bool:
        """Whether a streak of failed runs is open."""
        return self._failed_runs.failing

    def written(
        self, step: StepTimer, counts: Mapping[str, int], *, failed: bool, failure: Exception | None = None
    ) -> None:
        """Ends the run's `step`, or leaves it unwritten. A failed run writes its line only when it is the first of its
        streak, as a warning with its `reason` that names the type of `failure` when there is one; the run that ends a
        streak writes its line with the streak's length, whatever it did; any other run writes its line only when it
        did work.
        """
        step.add(**counts)
        if failed:
            if self._failed_runs.fail(step, RunFailure.STEP_FAILED):
                if failure is None:
                    step.end()
                else:
                    step.end_failed(failure)
        elif self._failed_runs.recover(step) or any(counts.values()):
            step.end()
