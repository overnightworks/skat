"""An auction plan's kind `jump` is written: the hold-back that kept it out of the column goes.

Contracts nothing: the release before this one already lists `jump`, so it reads and writes every row this one does.
"""

from alembic import op

revision = "0073"
down_revision = "0072"


def upgrade() -> None:
    op.execute("ALTER TABLE auction_plans DROP CONSTRAINT kind_held_back")
