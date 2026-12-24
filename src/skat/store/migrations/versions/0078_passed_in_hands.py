"""A series and a rule set hold the Baguette penalty, empty where the variant is off, and a table that plays it keeps
who sat in each hand all three passed in.

Expand only, so the release before this one serves on the new schema: it names neither the new column nor the table,
and the rows of the table go with their series, which that release deletes without knowing the table.
"""

from alembic import op

revision = "0078"
down_revision = "0077"

KINDS = "'person', 'agent'"


def upgrade() -> None:
    for table in ("series", "rule_sets"):
        op.execute(f"ALTER TABLE {table} ADD COLUMN baguette_penalty smallint")
    seats = "".join(
        f" seat_{seat}_account text NOT NULL,"
        f" seat_{seat}_name text,"
        f" seat_{seat}_kind text NOT NULL"
        f" CONSTRAINT passed_in_hands_seat_{seat}_kind_is_a_kind CHECK (seat_{seat}_kind IN ({KINDS})),"
        for seat in (1, 2, 3)
    )
    op.execute(
        "CREATE TABLE passed_in_hands ("
        " table_id text NOT NULL,"
        " series_number smallint NOT NULL"
        " CONSTRAINT passed_in_hands_series_number_counts_from_one CHECK (series_number >= 1),"
        " ordinal smallint NOT NULL"
        " CONSTRAINT passed_in_hands_ordinal_counts_from_one CHECK (ordinal >= 1),"
        " after_game smallint NOT NULL"
        " CONSTRAINT passed_in_hands_after_game_is_not_negative CHECK (after_game >= 0),"
        f"{seats}"
        " PRIMARY KEY (table_id, series_number, ordinal),"
        " FOREIGN KEY (table_id, series_number) REFERENCES series (table_id, number) ON DELETE CASCADE)"
    )
