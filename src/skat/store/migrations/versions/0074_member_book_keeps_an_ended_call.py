"""A row keeps a call that ended by its inviter and its end alone, with no invitation.

Declares a contraction, because the one compound check that replaces the two old ones is a check the expand test cannot
read as widening; it contracts nothing the release before reads. That release writes an ended call with its invitation's
id and owner and this one with neither, and both satisfy the new check, which holds every row the old checks held. A
row of the new shape reads to the old release as a row with no invitation, so its caller is not told how the call
ended; the call is kept 30 seconds only.
"""

from alembic import op

CONTRACTS = True

revision = "0074"
down_revision = "0073"

HOLDS_A_CALL = (
    "(ended_outcome IS NULL AND num_nonnulls(invitation_id, invitation_expires_at, owner_account, inviter_account)"
    " IN (0, 4)) OR (ended_outcome IS NOT NULL AND invitation_expires_at IS NOT NULL AND inviter_account IS NOT NULL)"
)


def upgrade() -> None:
    op.execute("ALTER TABLE member_book DROP CONSTRAINT member_book_invitation_is_all_or_nothing")
    op.execute("ALTER TABLE member_book DROP CONSTRAINT member_book_an_outcome_ends_an_invitation")
    op.create_check_constraint("member_book_holds_an_invitation_or_an_ended_call", "member_book", HOLDS_A_CALL)
