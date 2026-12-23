"""A browser's web push subscription, stored for the signed-in account and removed again.

A subscription's address and keys let their holder ring the device, so no answer and no log line repeats one.
"""

from typing import TYPE_CHECKING, Annotated, Final, Protocol

import structlog
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from skat.table.records import WebPushSubscriptionId
from skat.web.languages import language_of_request
from skat.web.mcp import Exclusion, excluded
from skat.web.tables import actor_of
from skat.web.web_push_target import SubscriptionRefusal, accepted_endpoint

if TYPE_CHECKING:
    from skat.web.words import Language

WEB_PUSH_SUBSCRIPTIONS_PATH: Final = "/api/web-push/subscriptions"
# An answer belongs to its session's account, so no cache may keep it past the gate.
NO_STORE: Final = {"Cache-Control": "no-store"}

log = structlog.get_logger()


class WebPushSubscriptions(Protocol):
    def store(self, account_id: str, *, endpoint: str, p256dh: str, auth: str, language: Language) -> str:
        """Hold the subscription for this account and return its id; an endpoint already held keeps its id and goes to
        this account. The account keeps only the ones it stored most recently.
        """
        ...

    def remove(self, account_id: str, subscription_id: WebPushSubscriptionId) -> bool:
        """Remove the account's own subscription; False where the account holds none with this id."""
        ...


class SubscriptionKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p256dh: str
    auth: str


class SubscriptionRequest(BaseModel):
    """What the browser's `PushSubscription.toJSON()` gives: the account comes from the session."""

    model_config = ConfigDict(extra="forbid")

    endpoint: str
    # Every browser sends it; Skat learns that a subscription lapsed from its push service.
    expiration_time: Annotated[float | None, Field(alias="expirationTime")] = None
    keys: SubscriptionKeys


class SubscriptionAnswer(BaseModel):
    id: str


class SubscriptionRefusalAnswer(BaseModel):
    reason: SubscriptionRefusal


def create_web_push_router(subscriptions: WebPushSubscriptions) -> APIRouter:
    router = APIRouter()

    @router.put(
        WEB_PUSH_SUBSCRIPTIONS_PATH,
        response_model=SubscriptionAnswer,
        responses={422: {"model": SubscriptionRefusalAnswer, "description": "Skat does not take this subscription."}},
        openapi_extra=excluded(Exclusion.DEVICE_SUBSCRIPTION),
    )
    async def store_web_push_subscription(
        body: SubscriptionRequest, request: Request, response: Response
    ) -> Response | SubscriptionAnswer:
        response.headers.update(NO_STORE)
        endpoint = accepted_endpoint(body.endpoint, body.keys.p256dh, body.keys.auth)
        if isinstance(endpoint, SubscriptionRefusal):
            log.info("web_push_subscription.refused", reason=endpoint.value)
            refusal = SubscriptionRefusalAnswer(reason=endpoint)
            return JSONResponse(refusal.model_dump(mode="json"), status_code=422, headers=NO_STORE)
        subscription_id = await run_in_threadpool(
            subscriptions.store,
            actor_of(request).account_id,
            endpoint=endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            language=language_of_request(request),
        )
        log.info("web_push_subscription.stored", subscription_id=subscription_id)
        return SubscriptionAnswer(id=subscription_id)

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
