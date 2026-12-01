"""The code path clears a seat's auction plan on a deal and on a change of the chair's occupant itself, so no trigger
has to clear it beside a release that does not name the plans.

The release before this one writes `auction_plans` with every deal and every chair it writes and reads no trigger; this
step drops the two triggers and their functions that migration 0057 created.

`CONTRACTS` ends what the release before 0057 reads: a run that skips the release which carries 0065 serves this
revision alone, because a release that predates the plans still needs the triggers.
"""

from alembic import op

revision = "0066"
down_revision = "0065"

CONTRACTS = True


def upgrade() -> None:
    op.execute("DROP TRIGGER a_change_of_occupant_clears_the_auction_plan ON chairs")
    op.execute("DROP FUNCTION a_change_of_occupant_clears_the_auction_plan()")
    op.execute("DROP TRIGGER a_deal_clears_the_auction_plans ON hand_cards")
    op.execute("DROP FUNCTION a_deal_clears_the_auction_plans()")


def downgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION a_deal_clears_the_auction_plans() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM auction_plans WHERE table_id IN (SELECT table_id FROM dealt);
            RETURN NULL;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER a_deal_clears_the_auction_plans AFTER INSERT ON hand_cards "
        "REFERENCING NEW TABLE AS dealt FOR EACH STATEMENT EXECUTE FUNCTION a_deal_clears_the_auction_plans()"
    )
    op.execute(
        """
        CREATE FUNCTION a_change_of_occupant_clears_the_auction_plan() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM auction_plans WHERE table_id = NEW.table_id AND seat = NEW.seat;
            RETURN NULL;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER a_change_of_occupant_clears_the_auction_plan AFTER UPDATE OF account_id ON chairs "
        "FOR EACH ROW WHEN (OLD.account_id IS DISTINCT FROM NEW.account_id) "
        "EXECUTE FUNCTION a_change_of_occupant_clears_the_auction_plan()"
    )
