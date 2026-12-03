"""A table's style is checked for its form only, a look's id, so that a look's manifest alone makes its style valid.

Expand only, so the release before this one serves on the new schema: every value the list admitted meets the format,
and that release writes only those values. The column and its default stay.
"""

from alembic import op

revision = "0071"
down_revision = "0070"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE tables DROP CONSTRAINT tables_style_is_a_style,"
        " ADD CONSTRAINT tables_style_is_a_look_id CHECK (style ~ '^[a-z][a-z0-9-]{0,31}$')"
    )
