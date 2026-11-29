"""A chair stores the table version at which its occupant sat down, which names the occupant's stay: the member's
window tells it as its generation, and it never repeats for an account at a table because versions only grow.

A chair occupied now takes its table's current version, which is no less than the version that seated it, so it
differs from every earlier stay of the same account. The release before this one writes chairs without the column,
which then keeps its default or the value of the stay before.
"""

from alembic import op

revision = "0062"
down_revision = "0061"


def upgrade() -> None:
    op.execute("ALTER TABLE chairs ADD COLUMN seated_at integer NOT NULL DEFAULT 0")
    op.execute(
        "UPDATE chairs SET seated_at = tables.version FROM tables"
        " WHERE tables.id = chairs.table_id AND chairs.account_id IS NOT NULL"
    )
