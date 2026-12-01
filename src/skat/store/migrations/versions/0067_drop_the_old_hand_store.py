"""The hand's old store goes: the five step tables and the hand columns of `tables`, which only the release before the
hand log wrote.

The release before this one names none of them: it reads and writes the hand log alone, and writes `hands.stamp_version`
without ever reading it. This step drops `auction_actions`, `declaring_steps`, `pushing_steps`, `played_cards` and
`kontra_words` with their checks, unique constraints and foreign keys, and the ten columns of `tables` that held a
hand's standing state and its act traces, with the standing checks on them. `hands.stamp_version` may hold NULL, since
this release stops writing it; a later release drops the column once no pod writes it.

`CONTRACTS` ends what the release before the hand log reads: a run that skips the release which carries 0066 serves this
revision alone. There is no downgrade: a restored table would come back without its rows, and an empty old store would
lie.
"""

from alembic import op

revision = "0067"
down_revision = "0066"

CONTRACTS = True

OLD_STEP_TABLES = ("auction_actions", "declaring_steps", "pushing_steps", "played_cards", "kontra_words")
OLD_HAND_COLUMNS = (
    "give_up_asked_by",
    "give_up_declined_by",
    "give_up_claim",
    "give_up_agreed_by",
    "shortening_refused_by",
    "give_up_open",
    "played_open",
    "abort_yes_seats",
    "hand_aborted",
    "act_traceparents",
)


def upgrade() -> None:
    for table in OLD_STEP_TABLES:
        op.execute(f"DROP TABLE {table}")
    drops = ", ".join(f"DROP COLUMN {column}" for column in OLD_HAND_COLUMNS)
    op.execute(f"ALTER TABLE tables {drops}")
    op.execute("ALTER TABLE hands ALTER COLUMN stamp_version DROP NOT NULL")
