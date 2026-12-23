"""A session holds the account's choice of light or dark, which webauth's session store reads and writes. The release
before names the columns it reads and writes, so its sessions leave the new one empty, which reads as no choice.
"""

from alembic import op

revision = "0077"
down_revision = "0076"


def upgrade() -> None:
    op.execute("ALTER TABLE sessions ADD COLUMN account_theme text")
