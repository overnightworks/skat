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

OLD_STEP_TABLES = ("auction_actions", "declaring_steps", "pushing_steps", "played_cards", "kontra_words")

STALE_TABLES = """
    SELECT t.id FROM tables t
    WHERE t.end_reason IS NULL AND t.dealer IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM hands h WHERE h.table_id = t.id AND h.stamp_version = t.version)
    ORDER BY t.id FOR UPDATE OF t
"""

# The arms are the sorts of step in the order of the acts, each with the keys that order the log and `NULL` for what the
# step lacks. The cards and the words are one phase: a word said after n cards follows the n-th and precedes the next.
# The hands of one series number their acts (series number - 1) * 100 + deals thousands up, the ending acts at the end
# of the thousand.
INSERT_STEPS = """
    INSERT INTO hand_steps (table_id, ordinal, kind, position, value, suit, rank, second_suit, second_rank, game, hand,
        ouvert, announcement, word, traceparent)
    WITH steps AS (SELECT table_id, 0 AS phase, 0 AS first_key, 0 AS second_key, 'deal' AS kind, NULL::text AS position,
            NULL::smallint AS value, NULL::text AS suit, NULL::text AS rank, NULL::text AS second_suit,
            NULL::text AS second_rank, NULL::text AS game, NULL::boolean AS hand, NULL::boolean AS ouvert,
            NULL::text AS announcement, NULL::text AS word
        FROM (SELECT id AS table_id FROM tables t WHERE EXISTS (SELECT 1 FROM auction_actions WHERE table_id = t.id)
            OR EXISTS (SELECT 1 FROM declaring_steps WHERE table_id = t.id)
            OR EXISTS (SELECT 1 FROM pushing_steps WHERE table_id = t.id)
            OR EXISTS (SELECT 1 FROM played_cards WHERE table_id = t.id)
            OR EXISTS (SELECT 1 FROM kontra_words WHERE table_id = t.id)
            OR EXISTS (SELECT 1 FROM hand_cards WHERE table_id = t.id)) AS dealt
        WHERE table_id IN :ids
        UNION ALL SELECT table_id, 1 AS phase, ordinal AS first_key, 0 AS second_key, action AS kind,
            position::text AS position, value::smallint AS value, NULL::text AS suit, NULL::text AS rank,
            NULL::text AS second_suit, NULL::text AS second_rank, NULL::text AS game, NULL::boolean AS hand,
            NULL::boolean AS ouvert, NULL::text AS announcement, NULL::text AS word
        FROM auction_actions WHERE table_id IN :ids
        UNION ALL SELECT table_id, 2 AS phase, ordinal AS first_key, 0 AS second_key,
            CASE action WHEN 'take' THEN 'stage-take' WHEN 'put-back' THEN 'stage-put' WHEN 'push' THEN 'stage-push'
                WHEN 'grand-hand' THEN 'stage-grand-hand' END AS kind,
            position::text AS position, NULL::smallint AS value, first_suit::text AS suit, first_rank::text AS rank,
            second_suit::text AS second_suit, second_rank::text AS second_rank, NULL::text AS game,
            NULL::boolean AS hand, NULL::boolean AS ouvert, NULL::text AS announcement, NULL::text AS word
        FROM pushing_steps WHERE table_id IN :ids
        UNION ALL SELECT table_id, 3 AS phase, ordinal AS first_key, 0 AS second_key,
            CASE action WHEN 'take' THEN 'take-skat' ELSE action END AS kind, NULL::text AS position,
            NULL::smallint AS value, first_suit::text AS suit, first_rank::text AS rank,
            second_suit::text AS second_suit, second_rank::text AS second_rank, game::text AS game,
            hand::boolean AS hand, ouvert::boolean AS ouvert, announcement::text AS announcement, NULL::text AS word
        FROM declaring_steps WHERE table_id IN :ids
        UNION ALL SELECT table_id, 4 AS phase, 2 * ordinal AS first_key, 0 AS second_key, 'card' AS kind,
            position::text AS position, NULL::smallint AS value, suit::text AS suit, rank::text AS rank,
            NULL::text AS second_suit, NULL::text AS second_rank, NULL::text AS game, NULL::boolean AS hand,
            NULL::boolean AS ouvert, NULL::text AS announcement, NULL::text AS word
        FROM played_cards WHERE table_id IN :ids
        UNION ALL SELECT table_id, 4 AS phase, 2 * cards_before + 1 AS first_key, ordinal AS second_key, 'word' AS kind,
            position::text AS position, NULL::smallint AS value, NULL::text AS suit, NULL::text AS rank,
            NULL::text AS second_suit, NULL::text AS second_rank, NULL::text AS game, NULL::boolean AS hand,
            NULL::boolean AS ouvert, NULL::text AS announcement, word::text AS word
        FROM kontra_words WHERE table_id IN :ids),
    ordered AS (
        SELECT steps.*, (row_number() OVER (PARTITION BY table_id ORDER BY phase, first_key, second_key))::smallint
            AS ordinal
        FROM steps
    )
    SELECT o.table_id, o.ordinal, o.kind, o.position, o.value, o.suit, o.rank, o.second_suit, o.second_rank, o.game,
        o.hand, o.ouvert, o.announcement, o.word,
        t.act_traceparents ->> ((((t.series_number - 1) * 100 + s.deals) * 1000) + o.ordinal)::text
    FROM ordered o
    JOIN tables t ON t.id = o.table_id
    JOIN series s ON s.table_id = t.id AND s.number = t.series_number
"""

# The release before writes a JSON null, not an SQL one, for a table with no traced act. The ending acts stand in the
# slots 990 to 999 of the hand's thousand.
INSERT_HANDS = """
    INSERT INTO hands (table_id, give_up_asked_by, give_up_declined_by, give_up_claim, give_up_agreed_by,
        give_up_open, shortening_refused_by, played_open, abort_yes_seats, aborted, end_traceparent, stamp_version)
    SELECT t.id, t.give_up_asked_by, t.give_up_declined_by, t.give_up_claim, t.give_up_agreed_by, t.give_up_open,
        t.shortening_refused_by, t.played_open, t.abort_yes_seats, t.hand_aborted,
        (
            SELECT trace.value FROM jsonb_each_text(coalesce(nullif(t.act_traceparents, 'null'::jsonb), '{}'::jsonb))
                AS trace
            WHERE trace.key::bigint BETWEEN (((t.series_number - 1) * 100 + s.deals) * 1000) + 990
                AND (((t.series_number - 1) * 100 + s.deals) * 1000) + 999
            ORDER BY trace.key::bigint LIMIT 1
        ),
        t.version
    FROM tables t
    JOIN series s ON s.table_id = t.id AND s.number = t.series_number
    WHERE t.id IN :ids
"""


def upgrade() -> None:
    connection = op.get_bind()
    stale = connection.execute(sa.text(STALE_TABLES)).scalars().all()
    if stale:
        for statement in (
            "DELETE FROM hand_steps WHERE table_id IN :ids",
            "DELETE FROM hands WHERE table_id IN :ids",
            INSERT_STEPS,
            INSERT_HANDS,
        ):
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
