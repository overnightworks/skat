"""A series and a rule set hold the switch „Schenken ablehnen heißt Schneider“, a hand holds the open request's being an
offer and the level the declarer's refusals demanded, and a list entry holds that level; every row that exists reads the
switch off, no offer and no demand.

Expand only, so the release before this one serves on the new schema: it names none of the new columns, reads and
writes each table through its own column lists and leaves them at their defaults. The two lists of announcements each
hold their column's default, which the release before never writes anything else to.
"""

from alembic import op

revision = "0068"
down_revision = "0067"

ANNOUNCEMENTS = "'none', 'schneider', 'schwarz'"


def upgrade() -> None:
    for table in ("series", "rule_sets"):
        op.execute(f"ALTER TABLE {table} ADD COLUMN give_up_refusing_costs_schneider boolean NOT NULL DEFAULT false")
    op.execute(
        "ALTER TABLE hands ADD COLUMN give_up_offer boolean NOT NULL DEFAULT false,"
        " ADD COLUMN give_up_demanded text NOT NULL DEFAULT 'none',"
        f" ADD CONSTRAINT hands_give_up_demanded_is_an_announcement CHECK (give_up_demanded IN ({ANNOUNCEMENTS}))"
    )
    op.execute(
        "ALTER TABLE game_list ADD COLUMN demanded text NOT NULL DEFAULT 'none',"
        f" ADD CONSTRAINT game_list_demanded_is_an_announcement CHECK (demanded IN ({ANNOUNCEMENTS}))"
    )
