"""The key a browser subscribes to web push with, its subscription, stored for the signed-in account and removed again,
and the push that confirms a new one.

A subscription's address and keys let their holder ring the device, so no answer and no log line repeats one.
"""

import hashlib
import json
import logging
from contextlib import suppress
from typing import TYPE_CHECKING, Annotated, Final, Protocol

import structlog
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from logline import StepTimer, unit_trace
from pydantic import BaseModel, ConfigDict, Field

from skat.table.records import WebPushSubscriptionId
from skat.web.constants import WEB_PUSH_KEY_PATH
from skat.web.languages import language_of_request
from skat.web.mcp import Exclusion, excluded
from skat.web.tables import actor_of
from skat.web.words import text
from skat.web_push.sender import PushOutcome
from skat.web_push.target import SubscriptionRefusal, base64url, checked_subscription

if TYPE_CHECKING:
    from skat.table.records import StoredWebPushSubscription
    from skat.web.words import Language
    from skat.web_push.sender import WebPushSender
    from skat.web_push.target import CheckedSubscription

WEB_PUSH_SUBSCRIPTIONS_PATH: Final = "/api/web-push/subscriptions"
# An answer belongs to its session's account, so no cache may keep it past the gate.
NO_STORE: Final = {"Cache-Control": "no-store"}
# How long a push service holds a push for a device that is offline.
PUSH_TIME_TO_LIVE_SECONDS: Final = 900
# The member by which a browser knows WebKit's declarative push message.
DECLARATIVE_PUSH: Final = 8030
# As base64url, the 32 characters that are the longest topic Apple takes.
TOPIC_BYTES: Final = 24

log = structlog.get_logger()
_STEP_LOGGER = logging.getLogger(__name__)


class WebPushSubscriptions(Protocol):
    def store(
        self, account_id: str, *, endpoint: str, p256dh: str, auth: str, language: Language
    ) -> StoredWebPushSubscription:
        """Hold the subscription for this account; an endpoint already held keeps its id and goes to this account. The
        account keeps only the ones it stored most recently.
        """
        ...

    def remove(self, account_id: str, subscription_id: WebPushSubscriptionId) -> bool:
        """Remove the account's own subscription; False where the account holds none with this id."""
        ...

    def forget(self, subscription_id: WebPushSubscriptionId) -> None:
        """Remove the subscription, whichever account holds it."""
        ...


class SubscriptionKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p256dh: Annotated[str, Field(repr=False)]
    auth: Annotated[str, Field(repr=False)]


class SubscriptionRequest(BaseModel):
    """What the browser's `PushSubscription.toJSON()` gives: the account comes from the session."""

    model_config = ConfigDict(extra="forbid")

    endpoint: Annotated[str, Field(repr=False)]
    # Every browser sends it; Skat learns that a subscription lapsed from its push service.
    expiration_time: Annotated[float | None, Field(alias="expirationTime")] = None
    keys: SubscriptionKeys


class KeyAnswer(BaseModel):
    key: str


class SubscriptionAnswer(BaseModel):
    id: str


class SubscriptionRefusalAnswer(BaseModel):
    reason: SubscriptionRefusal


def _confirmation(language: Language, public_origin: str) -> bytes:
    """The declarative push message, which a browser shows without a script of Skat's."""
    notification = {
        "title": text(language, "app.name"),
        "body": text(language, "push.confirmation"),
        "navigate": public_origin,
    }
    return json.dumps({"web_push": DECLARATIVE_PUSH, "notification": notification}).encode()


async def _ring(
    subscriptions: WebPushSubscriptions,
    sender: WebPushSender,
    subscription: CheckedSubscription,
    subscription_id: WebPushSubscriptionId,
    message: bytes,
) -> None:
    """Send one push and write its one line; an address its push service no longer knows goes."""
    # A trace of its own: the push service reads the trace id, which would otherwise link one device's push to
    # another's. No exception leaves: the step's line names its kind, while the server's line for an unhandled one
    # would carry its message, which may name the address.
    with (
        unit_trace(None),
        suppress(Exception),
        StepTimer("web_push.ended", _STEP_LOGGER, subscription_id=subscription_id.value) as step,
    ):
        topic = base64url(hashlib.sha256(subscription_id.value.encode()).digest()[:TOPIC_BYTES])
        outcome = await sender.send(subscription, message, time_to_live_seconds=PUSH_TIME_TO_LIVE_SECONDS, topic=topic)
        if outcome is PushOutcome.GONE:
            await run_in_threadpool(subscriptions.forget, subscription_id)
            step.reason(outcome)
        elif outcome is not PushOutcome.ACCEPTED:
            step.handled()
            step.fail(outcome)


def create_web_push_router(
    subscriptions: WebPushSubscriptions, sender: WebPushSender, *, public_origin: str
) -> APIRouter:
    router = APIRouter()

    @router.get(WEB_PUSH_KEY_PATH, openapi_extra=excluded(Exclusion.DEVICE_SUBSCRIPTION))
    async def web_push_key(response: Response) -> KeyAnswer:
        response.headers.update(NO_STORE)
        return KeyAnswer(key=sender.public_key)

    @router.put(
        WEB_PUSH_SUBSCRIPTIONS_PATH,
        response_model=SubscriptionAnswer,
        responses={422: {"model": SubscriptionRefusalAnswer, "description": "Skat does not take this subscription."}},
        openapi_extra=excluded(Exclusion.DEVICE_SUBSCRIPTION),
    )
    async def store_web_push_subscription(
        body: SubscriptionRequest, request: Request, response: Response, after_the_answer: BackgroundTasks
    ) -> Response | SubscriptionAnswer:
        response.headers.update(NO_STORE)
        subscription = checked_subscription(body.endpoint, body.keys.p256dh, body.keys.auth)
        if isinstance(subscription, SubscriptionRefusal):
            log.info("web_push_subscription.refused", reason=subscription.value)
            refusal = SubscriptionRefusalAnswer(reason=subscription)
            return JSONResponse(refusal.model_dump(mode="json"), status_code=422, headers=NO_STORE)
        language = language_of_request(request)
        stored = await run_in_threadpool(
            subscriptions.store,
            actor_of(request).account_id,
            endpoint=subscription.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            language=language,
        )
        log.info("web_push_subscription.stored", subscription_id=stored.id.value)
        # A browser stores its subscription again on each visit, and only the first store is confirmed.
        if stored.is_new:
            message = _confirmation(language, public_origin)
            after_the_answer.add_task(_ring, subscriptions, sender, subscription, stored.id, message)
        return SubscriptionAnswer(id=stored.id.value)

    @router.delete(
        WEB_PUSH_SUBSCRIPTIONS_PATH + "/{subscription_id}",
        status_code=204,
        responses={404: {"description": "The caller holds no subscription with this id."}},
        openapi_extra=excluded(Exclusion.DEVICE_SUBSCRIPTION),
    )
    async def remove_web_push_subscription(subscription_id: str, request: Request) -> Response:
        parsed = WebPushSubscriptionId.parse(subscription_id)
        account_id = actor_of(request).account_id
        if parsed is None or not await run_in_threadpool(subscriptions.remove, account_id, parsed):
            raise HTTPException(status_code=404, detail="subscription not found", headers=NO_STORE)
        # The id is the stored one: the caller's text reaches no line unless a row had it.
        log.info("web_push_subscription.removed", subscription_id=subscription_id)
        return Response(status_code=204, headers=NO_STORE)

    return router
