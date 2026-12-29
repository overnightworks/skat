"""A server clock a test moves forward."""

import time
from datetime import UTC, datetime, timedelta


class WaitedClock:
    """The server's clock, which a test moves forward to let the minute pass without waiting for it."""

    def __init__(self) -> None:
        self._passed = 0.0

    def __call__(self) -> float:
        return time.monotonic() + self._passed

    def moment(self) -> datetime:
        """The same time as a date, which the table service stamps its tables with."""
        return datetime.now(UTC) + timedelta(seconds=self._passed)

    def pass_seconds(self, seconds: float) -> None:
        self._passed += seconds
