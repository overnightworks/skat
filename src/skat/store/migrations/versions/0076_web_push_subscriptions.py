"""A browser that turned web push on is stored as one row of its account, found again by its endpoint. The release
before knows no such table and writes none.
"""

from alembic import op

revision = "0076"
down_revision = "0075"


def upgrade() -> None:
    op.execute(
        "CREATE TABLE web_push_subscriptions ("
        " id text PRIMARY KEY,"
        " account_id text NOT NULL,"
        " endpoint text NOT NULL UNIQUE,"
        " p256dh text NOT NULL,"
        " auth text NOT NULL,"
        " language text NOT NULL,"
        " stored_at timestamptz NOT NULL)"
    )
    op.execute("CREATE INDEX web_push_subscriptions_by_account ON web_push_subscriptions (account_id, stored_at)")
