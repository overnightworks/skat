from dataclasses import dataclass
from datetime import timedelta
from typing import Final

# A pod that dies loses its people from every read once this has passed since their last renewal.
STREAM_LEASE_LASTS: Final = timedelta(seconds=30)
# An open stream renews its lease this often and the pods sweep lapsed leases this often; the leases last longer than
# a renewal, so a pod that dies loses its people within the lease plus one sweep.
STREAM_RENEWAL_EVERY: Final = timedelta(seconds=10)
LAPSE_SWEEP_EVERY: Final = timedelta(seconds=5)
# Every pod looks for due chair holds and empty tables' ended waits this often, so a chair is freed and an empty table
# ends at most this late.
HOLD_SWEEP_EVERY_SECONDS: Final = 5
# Every pod looks for pauses that are over and asks that fall due this often, so a table is dealt and an agent asked
# again at most this late.
PAUSE_SWEEP_EVERY_SECONDS: Final = 1


@dataclass(frozen=True, kw_only=True)
class PresenceTimers:
    """How long a stream's lease lasts and how often the pods renew it and sweep what is due: the composition root
    passes them in, production runs the defaults, and a test's pods run short ones so that their waits are short.
    A renewal comes more often than the lease lasts.
    """

    stream_lease_lasts: timedelta = STREAM_LEASE_LASTS
    stream_renewal_every: timedelta = STREAM_RENEWAL_EVERY
    lapse_sweep_every: timedelta = LAPSE_SWEEP_EVERY
    hold_sweep_every_seconds: float = HOLD_SWEEP_EVERY_SECONDS
    pause_sweep_every_seconds: float = PAUSE_SWEEP_EVERY_SECONDS


PRODUCTION_TIMERS: Final = PresenceTimers()
