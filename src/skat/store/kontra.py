from typing import TYPE_CHECKING

from sqlalchemy import Column, ForeignKey, Table, Text, delete, insert, select

from skat.engine.kontra import Word
from skat.store.schema import POSITION_OF_TEXT, POSITION_TEXT, metadata, one_of, tables
from skat.table.records import NoWordSaid

if TYPE_CHECKING:
    from sqlalchemy.engine import Connection

kontra_no_words = Table(
    "kontra_no_words",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id), primary_key=True),
    Column("position", Text, primary_key=True),
    Column("word", Text, primary_key=True),
    one_of("position", POSITION_TEXT.values(), "kontra_no_words_position_is_a_position"),
    one_of("word", (word.value for word in Word), "kontra_no_words_word_is_a_word"),
)


def read_no_words(connection: Connection, table_id: str) -> frozenset[NoWordSaid]:
    rows = connection.execute(select(kontra_no_words).where(kontra_no_words.c.table_id == table_id))
    return frozenset(NoWordSaid(POSITION_OF_TEXT[row.position], Word(row.word)) for row in rows)


def write_no_words(connection: Connection, table_id: str, no_words: frozenset[NoWordSaid]) -> None:
    """Store the answers of no word so that exactly `no_words` stay."""
    stored = read_no_words(connection, table_id)
    for gone in stored - no_words:
        connection.execute(
            delete(kontra_no_words).where(
                kontra_no_words.c.table_id == table_id,
                kontra_no_words.c.position == POSITION_TEXT[gone.position],
                kontra_no_words.c.word == gone.word.value,
            )
        )
    for fresh in no_words - stored:
        connection.execute(
            insert(kontra_no_words).values(
                table_id=table_id, position=POSITION_TEXT[fresh.position], word=fresh.word.value
            )
        )
