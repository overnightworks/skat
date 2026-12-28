"""The stamp of `hands` goes: a column that no statement of the release before names.

The release before this one defines `hands.stamp_version` and neither reads nor writes it: every statement on `hands`
lists its columns. This step drops the column; every row and every check of `hands` stays.

`CONTRACTS` ends what a release that writes the stamp can do, since its save names a column that is gone: a run that
skips the release which carries 0079 serves this revision alone. There is no downgrade: a restored column would come
back without its stamps.
"""

from alembic import op

revision = "0080"
down_revision = "0079"

CONTRACTS = True


def upgrade() -> None:
    op.execute("ALTER TABLE hands DROP COLUMN stamp_version")
