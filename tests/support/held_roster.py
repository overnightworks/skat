import asyncio
import threading
from typing import TYPE_CHECKING

from tests.support.faulty_tables import HANG_DEADLINE_SECONDS

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from contextlib import AbstractAsyncContextManager
    from datetime import timedelta
    from typing import NoReturn

    from tandem import Hold, Lapse, Roster

    from skat.web.presence_roster import StreamLeases


class HeldRosterReads:
    """Stream leases whose roster reads wait before they reach the store from `hold` until `release`; `held` is set
    once one waits. A test that cuts the store while a read waits knows that no read in flight passed the store before
    the cut: the waiting one reaches the store after it.
    """

    def __init__(self, inner: StreamLeases) -> None:
        self._inner = inner
        self._open = threading.Event()
        self._open.set()
        self.held = threading.Event()

    def hold(self) -> None:
        self._open.clear()

    def release(self) -> None:
        self._open.set()

    def kept(self, holder: str, *, every: timedelta) -> AbstractAsyncContextManager[Hold]:
        return self._inner.kept(holder, every=every)

    async def live(self) -> Roster:
        if not self._open.is_set():
            self.held.set()
            assert await asyncio.to_thread(self._open.wait, HANG_DEADLINE_SECONDS)
        return await self._inner.live()

    async def serve_lapses(self, handle: Callable[[Lapse], Awaitable[None]], *, every: timedelta) -> NoReturn:
        await self._inner.serve_lapses(handle, every=every)
