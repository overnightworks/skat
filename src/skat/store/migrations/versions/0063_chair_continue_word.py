"""A chair stores the account that said it continues after each result.

The column is new and nullable, so no stored chair changes: every chair reads without the word. The word is read only
while the column is still the chair's account; the release before neither writes nor reads it, and a seating it makes
leaves the column behind, which then names another account.
"""

from alembic import op

revision = "0063"
down_revision = "0062"


def upgrade() -> None:
    op.execute("ALTER TABLE chairs ADD COLUMN continue_account text")
