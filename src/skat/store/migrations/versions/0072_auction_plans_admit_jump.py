"""An auction plan's kind admits `jump`, held back until the release after this one writes it.

Expand only, so the release before this one serves on the new schema: it writes only `limit` and `pass`, which the
list still holds. The hold-back keeps `jump` out of the column until a later release drops it.
"""

from alembic import op

revision = "0072"
down_revision = "0071"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE auction_plans DROP CONSTRAINT auction_plans_kind_is_a_kind,"
        " ADD CONSTRAINT auction_plans_kind_is_a_kind CHECK (kind IN ('limit', 'pass', 'jump')),"
        " ADD CONSTRAINT kind_held_back CHECK (kind <> ALL (ARRAY['jump']))"
    )
