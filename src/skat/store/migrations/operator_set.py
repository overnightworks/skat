"""The shared write of the operator's rule set: a revision of a version hands it the values it holds."""

import secrets
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

if TYPE_CHECKING:
    from collections.abc import Mapping


def install_operator_set(connection: sa.Connection, account_id: str, name: str, options: Mapping[str, object]) -> None:
    """Insert the set `name` of `account_id` with the option columns `options` names, or replace those columns on the
    set it already holds, keeping its id. A column the revision does not name is none of its business.
    """
    rule_sets = sa.table(
        "rule_sets",
        sa.column("id"),
        sa.column("owner_account"),
        sa.column("name"),
        *(sa.column(each, sa.types.NullType) for each in options),
    )
    insert = postgresql.insert(rule_sets).values(
        id=secrets.token_hex(16), owner_account=account_id, name=name, **options
    )
    connection.execute(
        insert.on_conflict_do_update(
            index_elements=[rule_sets.c.owner_account, rule_sets.c.name],
            set_={column: insert.excluded[column] for column in options},
        )
    )
