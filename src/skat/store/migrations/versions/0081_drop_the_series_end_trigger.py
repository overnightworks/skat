"""Every write of a series says itself who agreed to end it, when the proposal was made and who refused, so no trigger
has to read them out of the proposer and the accepter.

The release before this one writes all three with every save of a series and reads no trigger; this step drops the
trigger and its function that migration 0054 created. The column `end_accepter` stays, and no row changes.
"""

from alembic import op

revision = "0081"
down_revision = "0080"


def upgrade() -> None:
    op.execute("DROP TRIGGER series_end_written_by_the_release_before ON series")
    op.execute("DROP FUNCTION series_end_written_by_the_release_before()")
