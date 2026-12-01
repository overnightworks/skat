"""The hand log takes every live hand that only the step tables hold, and the release that ships this migration reads
and writes the log alone.

A live table that has dealt and whose `hands` row is missing or stamped with another version than the table's was last
moved by the release before the hand log, which writes the step tables and the hand columns of `tables` only. Its log
is rebuilt from them in the order the acts take (the deal, the auction, the pushing stage, the declaring, then the cards
with each word before the card it was said ahead of), and its `hands` row copies the hand columns. A step takes the
trace `act_traceparents` holds for the act's number, the hand's base number plus the step's ordinal, and the hand's end
takes the first trace among the last slots, where the ending acts stand, as the release before reads it. A table that
never dealt gets no row and a table the log holds current keeps its rows. An ended table loses the rows an earlier
release left. The step tables stay as they are, but a deleted table takes their rows with it (`ON DELETE CASCADE`):
the release before the hand log may still write them while it serves beside this revision, and the forgetting of an
ended table must not meet them.

`CONTRACTS` ends what the release before the hand log reads: a run that skips the release which writes both stores
serves this revision alone. The stale tables are locked in id order, as every command that locks several does.
"""

import sqlalchemy as sa
from alembic import op

revision = "0065"
down_revision = "0064"

CONTRACTS = True

# The hands of one series number their acts (series number - 1) * 100 + deals thousands up, the ending acts at the end
# of the thousand.
HAND_BASE = "(((t.series_number - 1) * 100 + s.deals) * 1000)"
FIRST_ENDING_SLOT = 990
# The release before writes a JSON null, not an SQL one, for a table with no traced act.
ACT_TRACES = "coalesce(nullif(t.act_traceparents, 'null'::jsonb), '{}'::jsonb)"
LAST_SLOT = 999

COLUMNS = {
    "position": "text",
    "value": "smallint",
    "suit": "text",
    "rank": "text",
    "second_suit": "text",
    "second_rank": "text",
    "game": "text",
    "hand": "boolean",
    "ouvert": "boolean",
    "announcement": "text",
    "word": "text",
}
OLD_STEP_TABLES = ("auction_actions", "declaring_steps", "pushing_steps", "played_cards", "kontra_words")
HAS_STEPS = " OR ".join(
    f"EXISTS (SELECT 1 FROM {each} WHERE table_id = t.id)"  # noqa: S608 - only this revision's fixed table names reach it
    for each in (*OLD_STEP_TABLES, "hand_cards")
)
STALE = (
    "t.end_reason IS NULL AND t.dealer IS NOT NULL"
    " AND NOT EXISTS (SELECT 1 FROM hands h WHERE h.table_id = t.id AND h.stamp_version = t.version)"
)


def _arm(source: str, *, phase: int, kind: str, order: str = "0", then: str = "0", **values: str) -> str:
    """The rows of one sort of step of the stale tables, with the keys that order the log and `NULL` for what the step
    lacks.
    """
    selected = ", ".join(
        f"{values.get(column, 'NULL')}::{sql_type} AS {column}" for column, sql_type in COLUMNS.items()
    )
    return (
        f"SELECT table_id, {phase} AS phase, {order} AS first_key, {then} AS second_key, {kind} AS kind, {selected}"  # noqa: S608 - only this revision's fixed text reaches it
        f" FROM {source} WHERE table_id IN :ids"
    )


def _steps_of_stale_tables() -> str:
    """The steps of the stale tables in the order of the acts, each with the keys that order them."""
    arms = (
        _arm(
            f"(SELECT id AS table_id FROM tables t WHERE {HAS_STEPS}) AS dealt",  # noqa: S608 - only this revision's fixed text reaches it
            phase=0,
            kind="'deal'",
        ),
        _arm("auction_actions", phase=1, kind="action", order="ordinal", position="position", value="value"),
        _arm(
            "pushing_steps",
            phase=2,
            kind=(
                "CASE action WHEN 'take' THEN 'stage-take' WHEN 'put-back' THEN 'stage-put'"
                " WHEN 'push' THEN 'stage-push' WHEN 'grand-hand' THEN 'stage-grand-hand' END"
            ),
            order="ordinal",
            position="position",
            suit="first_suit",
            rank="first_rank",
            second_suit="second_suit",
            second_rank="second_rank",
        ),
        _arm(
            "declaring_steps",
            phase=3,
            kind="CASE action WHEN 'take' THEN 'take-skat' ELSE action END",
            order="ordinal",
            suit="first_suit",
            rank="first_rank",
            second_suit="second_suit",
            second_rank="second_rank",
            game="game",
            hand="hand",
            ouvert="ouvert",
            announcement="announcement",
        ),
        # The cards and the words are one phase: a word said after n cards follows the n-th and precedes the next.
        _arm(
            "played_cards", phase=4, kind="'card'", order="2 * ordinal", position="position", suit="suit", rank="rank"
        ),
        _arm(
            "kontra_words",
            phase=4,
            kind="'word'",
            order="2 * cards_before + 1",
            then="ordinal",
            position="position",
            word="word",
        ),
    )
    return " UNION ALL ".join(arms)


def _statements() -> tuple[str, ...]:
    columns = ", ".join(COLUMNS)
    return (
        "DELETE FROM hand_steps WHERE table_id IN :ids",
        "DELETE FROM hands WHERE table_id IN :ids",
        f"""
        INSERT INTO hand_steps (table_id, ordinal, kind, {columns}, traceparent)
        WITH steps AS ({_steps_of_stale_tables()}),
        ordered AS (
            SELECT steps.*, (row_number() OVER (PARTITION BY table_id ORDER BY phase, first_key, second_key))::smallint
                AS ordinal
            FROM steps
        )
        SELECT o.table_id, o.ordinal, o.kind, {", ".join(f"o.{column}" for column in COLUMNS)},
            t.act_traceparents ->> ({HAND_BASE} + o.ordinal)::text
        FROM ordered o
        JOIN tables t ON t.id = o.table_id
        JOIN series s ON s.table_id = t.id AND s.number = t.series_number
        """,  # noqa: S608 - only this revision's fixed text reaches it
        f"""
        INSERT INTO hands (table_id, give_up_asked_by, give_up_declined_by, give_up_claim, give_up_agreed_by,
            give_up_open, shortening_refused_by, played_open, abort_yes_seats, aborted, end_traceparent, stamp_version)
        SELECT t.id, t.give_up_asked_by, t.give_up_declined_by, t.give_up_claim, t.give_up_agreed_by, t.give_up_open,
            t.shortening_refused_by, t.played_open, t.abort_yes_seats, t.hand_aborted,
            (
                SELECT trace.value FROM jsonb_each_text({ACT_TRACES}) AS trace
                WHERE trace.key::bigint BETWEEN {HAND_BASE} + {FIRST_ENDING_SLOT} AND {HAND_BASE} + {LAST_SLOT}
                ORDER BY trace.key::bigint LIMIT 1
            ),
            t.version
        FROM tables t
        JOIN series s ON s.table_id = t.id AND s.number = t.series_number
        WHERE t.id IN :ids
        """,  # noqa: S608 - only this revision's fixed text reaches it
    )


def upgrade() -> None:
    connection = op.get_bind()
    stale = (
        connection.execute(
            sa.text(f"SELECT t.id FROM tables t WHERE {STALE} ORDER BY t.id FOR UPDATE OF t")  # noqa: S608 - fixed text
        )
        .scalars()
        .all()
    )
    if stale:
        for statement in _statements():
            connection.execute(sa.text(statement).bindparams(sa.bindparam("ids", expanding=True)), {"ids": stale})
    connection.execute(
        sa.text("DELETE FROM hand_steps WHERE table_id IN (SELECT id FROM tables WHERE end_reason IS NOT NULL)")
    )
    connection.execute(
        sa.text("DELETE FROM hands WHERE table_id IN (SELECT id FROM tables WHERE end_reason IS NOT NULL)")
    )
    for each in OLD_STEP_TABLES:
        op.execute(
            f"ALTER TABLE {each} DROP CONSTRAINT {each}_table_id_fkey,"
            f" ADD CONSTRAINT {each}_table_id_fkey FOREIGN KEY (table_id) REFERENCES tables (id) ON DELETE CASCADE"
        )
