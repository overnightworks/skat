"""A table holds the time its next ask's pulse falls due, so that every pod sweeps the pulses that tell an awaited agent
and the service's lock decides which pod tells it.

Expand only, so the release before this one serves on the new schema: the column is nullable with no default and
that release neither reads nor writes it, so a table it inserts or a version it moves leaves the claim as it was, and
the sweep judges a claim it finds against the table's wait.
"""

from alembic import op

revision = "0070"
down_revision = "0069"


def upgrade() -> None:
    op.execute("ALTER TABLE tables ADD COLUMN ask_due_at timestamptz")
    op.execute("CREATE INDEX tables_by_ask_due ON tables (ask_due_at) WHERE ask_due_at IS NOT NULL")
