from dataclasses import replace
from typing import TYPE_CHECKING

from tandem.testing import FakeWakeBus
from webauth.rate_limit import SingleProcessRateLimitBackend
from webauth.testing.single_process_stores import SingleProcessStores

from skat.host.app import PodLinks, WebPush
from skat.web.sign_in import LoggingAuditSink
from tests.support.in_memory_held_answers import InMemoryHeldAnswers
from tests.support.in_memory_lease_record import InMemoryAgentPlace
from tests.support.in_memory_leases import InMemoryLeases
from tests.support.in_memory_reactions import InMemoryReactionLog

if TYPE_CHECKING:
    from webauth.ports import AuditSink


def in_memory_stores(audit: AuditSink | None = None) -> SingleProcessStores:
    return SingleProcessStores(audit=LoggingAuditSink() if audit is None else audit)


def in_process_rate_limits() -> SingleProcessRateLimitBackend:
    return SingleProcessRateLimitBackend()


class UnusedWebPushSubscriptions:
    """The web push port of an app whose test drives no subscription; the tests that do hand over the Postgres store."""

    def store(self, account_id, *, endpoint, p256dh, auth, language):
        raise NotImplementedError

    def remove(self, account_id, subscription_id):
        raise NotImplementedError

    def forget(self, subscription_id):
        raise NotImplementedError


class UnusedWebPushSender:
    """The sender of an app whose test drives no subscription."""

    async def send(self, subscription, payload, *, time_to_live_seconds, topic):
        raise NotImplementedError


def unused_web_push():
    """The web push ports of `create_app` for an app whose test drives no subscription."""
    return {"web_push": WebPush(subscriptions=UnusedWebPushSubscriptions(), sender=UnusedWebPushSender())}


def single_pod(*, chair_clock=None, chair_scheduler=None, **overrides: object) -> dict[str, object]:
    """The keyword arguments of `create_app` that other pods would share: here the ones one process keeps alone, and
    web push ports that no test through here reaches. The agents' leases run on `chair_clock` and end where
    `chair_scheduler`, if it keeps the store's timers, advances.
    """
    lease_clock = {} if chair_clock is None else {"clock": chair_clock}
    store_timer = getattr(chair_scheduler, "store_timer", None)
    links = PodLinks(
        rate_limits=in_process_rate_limits(),
        wake_channel=FakeWakeBus().pod(),
        place_store=InMemoryAgentPlace(**lease_clock, store_timer=store_timer),
        stream_leases=InMemoryLeases(),
        reactions=InMemoryReactionLog(**lease_clock),
        held_answers=InMemoryHeldAnswers(**lease_clock),
    )
    return {**unused_web_push(), "pods": replace(links, **overrides)}
