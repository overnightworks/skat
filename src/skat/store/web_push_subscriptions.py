"""The browsers that turned web push on, one row each, at most `SUBSCRIPTIONS_PER_ACCOUNT` for an account."""

from typing import TYPE_CHECKING, Final

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from skat.store.schema import web_push_subscriptions
from skat.table.records import StoredWebPushSubscription, WebPushSubscriptionId

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine
    from sqlalchemy.sql.elements import ColumnElement

__all__ = ["SUBSCRIPTIONS_PER_ACCOUNT", "PostgresWebPushSubscriptions"]

SUBSCRIPTIONS_PER_ACCOUNT: Final = 10
# The first half of the two-part advisory lock that queues one account's stores; any constant does, since two-part keys
# are a space of their own beside the one-part keys of the migration and the sign-in entries.
_ACCOUNT_LOCKS: Final = 1


class PostgresWebPushSubscriptions:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def store(
        self, account_id: str, *, endpoint: str, p256dh: str, auth: str, language: str
    ) -> StoredWebPushSubscription:
        """Hold the subscription for this account. An endpoint already held keeps its id and goes to this account with
        these keys and this language. The account's rows stored longest ago beyond the cap go in the same transaction.
        """
        new_id = WebPushSubscriptionId.random().value
        insertion = insert(web_push_subscriptions).values(
            id=new_id,
            account_id=account_id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            language=language,
            stored_at=func.clock_timestamp(),
        )
        renewed = ("account_id", "p256dh", "auth", "language", "stored_at")
        upsert = insertion.on_conflict_do_update(
            index_elements=[web_push_subscriptions.c.endpoint],
            set_={column: insertion.excluded[column] for column in renewed},
        ).returning(web_push_subscriptions.c.id)
        own = web_push_subscriptions.c.account_id == account_id
        kept = (
            select(web_push_subscriptions.c.id)
            .where(own)
            .order_by(web_push_subscriptions.c.stored_at.desc())
            .limit(SUBSCRIPTIONS_PER_ACCOUNT)
        )
        with self._engine.begin() as connection:
            # One account's stores queue: two at once would each miss the other's row and keep more than the cap.
            connection.execute(select(func.pg_advisory_xact_lock(_ACCOUNT_LOCKS, func.hashtext(account_id))))
            subscription_id = connection.execute(upsert).scalar_one()
            connection.execute(delete(web_push_subscriptions).where(own, web_push_subscriptions.c.id.not_in(kept)))
        # The row kept the id this call drew only where no row held the address, of two calls at once too.
        return StoredWebPushSubscription(WebPushSubscriptionId(subscription_id), is_new=subscription_id == new_id)

    def remove(self, account_id: str, subscription_id: WebPushSubscriptionId) -> bool:
        return self._delete(
            web_push_subscriptions.c.id == subscription_id.value, web_push_subscriptions.c.account_id == account_id
        )

    def forget(self, subscription_id: WebPushSubscriptionId) -> None:
        self._delete(web_push_subscriptions.c.id == subscription_id.value)

    def _delete(self, *row: ColumnElement[bool]) -> bool:
        with self._engine.begin() as connection:
            removed = connection.execute(delete(web_push_subscriptions).where(*row))
        return removed.rowcount == 1
