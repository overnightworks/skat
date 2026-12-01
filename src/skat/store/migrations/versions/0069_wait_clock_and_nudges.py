"""A table holds since when it has waited at its version, and a chair holds the nudges made at one version: the
version, the seats that nudged in order and the time of the last nudge.

Expand only, so the release before this one serves on the new schema: the wait start is not null and defaults to the
store's time, so a table that release inserts carries a start, and a version it moves keeps the older one. It names
none of the chair columns, so they stay as they are. Rows that exist take the migration's time as their start; a chair
reads its nudges only while their version is the table's and all three columns are set.
"""

from alembic import op

revision = "0069"
down_revision = "0068"


def upgrade() -> None:
    op.execute("ALTER TABLE tables ADD COLUMN waiting_since timestamptz NOT NULL DEFAULT now()")
    op.execute(
        "ALTER TABLE chairs"
        " ADD COLUMN nudge_version integer,"
        " ADD COLUMN nudge_seats smallint[],"
        " ADD COLUMN nudged_at timestamptz"
    )
