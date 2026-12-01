"""A chair stores the days its agent's runner keeps what it remembers of the stay, with the account that named them.

The columns are new and nullable, so no stored chair changes: every chair reads without a keep period. The period is
read only while `keep_account` is still the chair's account; the release before neither writes nor reads it, and a
seating it makes leaves the columns behind, which then name another account.
"""

from alembic import op

revision = "0064"
down_revision = "0063"


def upgrade() -> None:
    op.execute("ALTER TABLE chairs ADD COLUMN keep_account text, ADD COLUMN keep_days integer")
