"""A chair's stop outcome and an ended call's outcome are closed to the agents library's words, and a chair's nudges
and a give-up offer keep the shape their writers give them.

Declares a contraction, because a new check on a column that exists refuses writes, which the expand test cannot tell
from a contraction; it contracts nothing the release before writes, whose rows meet every rule. A row that breaks a
rule fails the migration, which then changes nothing.
"""

from alembic import op

CONTRACTS = True

revision = "0079"
down_revision = "0078"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE chairs"
        " ADD CONSTRAINT chairs_turn_state_stopped_is_a_stop_outcome"
        " CHECK (turn_state_stopped IN ('not_enabled', 'busy', 'budget_spent', 'unavailable')),"
        " ADD CONSTRAINT chairs_nudges_are_all_or_nothing"
        " CHECK (num_nonnulls(nudge_version, nudge_seats, nudged_at) IN (0, 3)),"
        " ADD CONSTRAINT chairs_nudge_seats_are_other_seats"
        " CHECK (cardinality(nudge_seats) >= 1 AND nudge_seats <@ ARRAY[1, 2, 3]::smallint[]"
        " AND seat <> ALL (nudge_seats))"
    )
    op.execute(
        "ALTER TABLE hands"
        " ADD CONSTRAINT hands_an_offer_is_asked_of_the_declarer_alone"
        " CHECK (NOT give_up_offer OR (give_up_asked_by IS NOT NULL AND give_up_claim IS NULL"
        " AND give_up_declined_by IS NULL AND give_up_agreed_by IS NULL AND NOT give_up_open))"
    )
    op.execute(
        "ALTER TABLE member_book"
        " ADD CONSTRAINT member_book_ended_outcome_is_an_outcome"
        " CHECK (ended_outcome IN ('no-answer', 'busy', 'owner-absent', 'not-everyone-agreed'))"
    )
