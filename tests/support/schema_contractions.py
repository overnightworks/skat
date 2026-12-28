import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy import inspect

if TYPE_CHECKING:
    from sqlalchemy import Engine

IGNORED_TABLES = frozenset({"alembic_version"})

# What a cut of a check must see, as Postgres prints it: the quoted texts and names it must not look into, what nests
# and the two words that join conditions, which a newline follows where a CASE comes next.
_TOKEN = re.compile(r"""'(?:[^']|'')*'|"[^"]*"|[()\[\]]|\bCASE\b|\bEND\b| (?:AND|OR)\s""")
_NESTING = {"(": 1, "[": 1, "CASE": 1, ")": -1, "]": -1, "END": -1}
# A column name, which Postgres puts in quotes where it is a reserved word.
_COLUMN = r'"?(?P<column>\w+)"?'
# Only a condition that is nothing but one column against a list of texts or numbers is read as an admission: the
# column holds one of the values, or a list of them. Any other form (an OR, `num_nonnulls`) is skipped, so that a `<>`
# inside one is no hold-back.
_LISTED = re.compile(rf"{_COLUMN} (?:= ANY \(|<@ )ARRAY\[(?P<values>[^\]]*)\]\)?")
# The hold-back of values from a column that holds one of them, and from a column that holds a list of them.
_HELD_BACK = (
    re.compile(rf"{_COLUMN} <> ALL \(ARRAY\[(?P<values>[^\]]*)\]\)"),
    re.compile(rf"NOT {_COLUMN} && ARRAY\[(?P<values>[^\]]*)\]"),
)
# A value of a list: a quoted text, or a number without the cast Postgres may print behind it.
_VALUE = re.compile(r"'(?P<text>[^']*)'|(?P<number>\d+(?:\.\d+)?)")
# A condition that is nothing but one column against one regular expression, as Postgres prints it.
_FORMAT = re.compile(rf"{_COLUMN} ~ '(?P<pattern>[^']*)'(?:::text)?")
# A default as Postgres prints it: one quoted text literal with an optional cast.
_PLAIN_TEXT_DEFAULT = re.compile(r"'(?P<value>[^']*)'(?:::[\w ]+)?")


def _values(listed: str) -> frozenset[str]:
    return frozenset(value["number"] or value["text"] for value in _VALUE.finditer(listed))


def _held_back(condition: str) -> re.Match[str] | None:
    return next(filter(None, (form.fullmatch(condition) for form in _HELD_BACK)), None)


def _encloses(condition: str) -> bool:
    """Whether the condition opens with a parenthesis that only its last character closes."""
    depth = 0
    for token in _TOKEN.finditer(condition):
        depth += _NESTING.get(token[0], 0)
        if not depth:
            return condition.startswith("(") and token.end() == len(condition)
    return False


def _conditions(check: str) -> list[str]:
    """The conditions a check holds for every row: its parts between the ANDs of its outermost level, each without
    parentheses around the whole of it, so that it reads the same alone and beside another. A check with an OR at that
    level stays whole: Postgres prints the arms without parentheses, so an AND there belongs to an arm.
    """
    # Postgres prints a CASE that opens a check, or a condition in parentheses, behind a newline.
    check = check.strip()
    depth = 0
    start = 0
    parts = []
    for token in _TOKEN.finditer(check):
        depth += _NESTING.get(token[0], 0)
        if depth:
            continue
        word = token[0].strip()
        if word == "OR":
            return [check]
        if word == "AND":
            parts.append(check[start : token.start()])
            start = token.end()
    parts.append(check[start:])
    return [(part[1:-1] if _encloses(part) else part).strip() for part in parts]


@dataclass(frozen=True)
class Admission:
    """What the checks on one column let a release write: the values its list admits and those it holds back."""

    listed: frozenset[str]
    held_back: frozenset[str]

    @property
    def writable(self) -> frozenset[str]:
        return self.listed - self.held_back


@dataclass(frozen=True)
class ColumnFacts:
    type: str
    not_null: bool
    default: str | None
    generated: bool = False


@dataclass(frozen=True, order=True)
class UniqueFacts:
    """A unique constraint or index by what it restricts: its keys (columns or expressions) and the predicate of a
    partial one, so that an unconditional index beside a partial one on the same columns is a new restriction.
    """

    keys: tuple[str, ...]
    predicate: str = ""

    def describe(self) -> str:
        return f"{self.keys} where {self.predicate}" if self.predicate else str(self.keys)


@dataclass(frozen=True)
class TableFacts:
    columns: dict[str, ColumnFacts]
    primary_key: tuple[str, ...]
    foreign_keys: frozenset[tuple[tuple[str, ...], str, tuple[str, ...]]]
    uniques: frozenset[UniqueFacts]
    conditions: frozenset[str]

    def admissions(self) -> dict[str, Admission]:
        """Per column with a list of admitted values: that list and what is held back from it."""
        listed: dict[str, frozenset[str]] = {}
        held_back: dict[str, frozenset[str]] = {}
        for condition in self.conditions:
            if found := _LISTED.fullmatch(condition):
                column, values = found["column"], _values(found["values"])
                listed[column] = listed.get(column, values) & values
            elif found := _held_back(condition):
                column = found["column"]
                held_back[column] = held_back.get(column, frozenset()) | _values(found["values"])
        return {column: Admission(values, held_back.get(column, frozenset())) for column, values in listed.items()}


def schema_facts(engine: Engine) -> dict[str, TableFacts]:
    """What an older revision's code can rely on in each table, as reflected from the database; constraint names
    are left out, because a rename changes nothing the code relies on.
    """
    inspector = inspect(engine)
    facts: dict[str, TableFacts] = {}
    for table in set(inspector.get_table_names()) - IGNORED_TABLES:
        unique_indexes = {
            UniqueFacts(
                tuple(index.get("expressions") or index["column_names"]),
                index["dialect_options"].get("postgresql_where") or "",
            )
            for index in inspector.get_indexes(table)
            if index["unique"]
        }
        constraints = {UniqueFacts(tuple(unique["column_names"])) for unique in inspector.get_unique_constraints(table)}
        facts[table] = TableFacts(
            columns={
                column["name"]: ColumnFacts(
                    str(column["type"]), not column["nullable"], column["default"], bool(column.get("computed"))
                )
                for column in inspector.get_columns(table)
            },
            primary_key=tuple(inspector.get_pk_constraint(table)["constrained_columns"]),
            foreign_keys=frozenset(
                (tuple(key["constrained_columns"]), key["referred_table"], tuple(key["referred_columns"]))
                for key in inspector.get_foreign_keys(table)
            ),
            uniques=frozenset(unique_indexes | constraints),
            conditions=frozenset(
                condition
                for check in inspector.get_check_constraints(table)
                for condition in _conditions(check["sqltext"])
            ),
        )
    return facts


def contractions(before: dict[str, TableFacts], after: dict[str, TableFacts]) -> list[str]:
    """What the step from `before` to `after` takes away from code that still runs on `before`, one text each."""
    found = [f"table {table} is dropped" for table in sorted(before.keys() - after.keys())]
    for table in sorted(before.keys() & after.keys()):
        found.extend(f"table {table}: {problem}" for problem in _table_contractions(before[table], after[table]))
    return found


def _table_contractions(before: TableFacts, after: TableFacts) -> list[str]:
    found = [f"column {name} is dropped" for name in sorted(before.columns.keys() - after.columns.keys())]
    for name, column in after.columns.items():
        found.extend(f"column {name}: {problem}" for problem in _column_contractions(before.columns.get(name), column))
    if before.primary_key != after.primary_key:
        found.append("the primary key changes")
    found.extend(
        f"a foreign key on {columns} is new" for columns, _, _ in sorted(after.foreign_keys - before.foreign_keys)
    )
    found.extend(
        f"a unique constraint or index on {unique.describe()} is new"
        for unique in sorted(after.uniques - before.uniques)
    )
    found.extend(
        f"the check {condition} is new"
        for condition in sorted(after.conditions - before.conditions)
        if not _only_widens_what_is_read(condition, before)
        and not _lists_a_new_column_by_its_default(condition, before, after)
    )
    return found


def _only_widens_what_is_read(condition: str, before: TableFacts) -> bool:
    """A new list that keeps every value of the old one, a hold-back of values the old one did not admit, or a format
    that every value of the old list meets."""
    if found := _LISTED.fullmatch(condition):
        old = before.admissions().get(found["column"])
        return old is not None and old.listed <= _values(found["values"])
    if found := _held_back(condition):
        old = before.admissions().get(found["column"])
        return old is not None and not old.listed & _values(found["values"])
    if found := _FORMAT.fullmatch(condition):
        old = before.admissions().get(found["column"])
        # Both anchors are written out, so Python's `re` reads the pattern as Postgres does: `fullmatch` refuses a value
        # with a trailing newline, which Python's `$` alone would admit.
        return old is not None and all(re.fullmatch(found["pattern"], value) for value in old.listed)
    return False


def _lists_a_new_column_by_its_default(condition: str, before: TableFacts, after: TableFacts) -> bool:
    """A list on a column the step adds, which the default of that column meets: a release from before the step
    never writes the column, so every row it inserts holds the default or NULL, and NULL meets a list.
    """
    found = _LISTED.fullmatch(condition)
    if not found or found["column"] in before.columns:
        return False
    column = after.columns[found["column"]]
    if column.generated or "''" in found["values"]:
        return False
    if column.default is None:
        return True
    literal = _PLAIN_TEXT_DEFAULT.fullmatch(column.default)
    return literal is not None and literal["value"] in _values(found["values"])


def _column_contractions(before: ColumnFacts | None, after: ColumnFacts) -> list[str]:
    if before is None:
        return ["is new and NOT NULL without a default"] if after.not_null and after.default is None else []
    found = []
    if before.type != after.type:
        found.append("changes its type")
    if after.not_null and not before.not_null:
        found.append("becomes NOT NULL")
    if before.default is not None and before.default != after.default:
        found.append("loses or changes its server default")
    return found


def admissions(facts: dict[str, TableFacts]) -> dict[tuple[str, str], Admission]:
    """The admission of every table and column that has one."""
    return {
        (table, column): admission
        for table, table_facts in facts.items()
        for column, admission in table_facts.admissions().items()
    }


def unreadable_by_the_release_before(before: dict[str, TableFacts], after: dict[str, TableFacts]) -> list[str]:
    """The values `after` lets a release write that the schema `before` does not list as read, one text each."""
    old_admissions = admissions(before)
    return [
        f"table {table}: column {column} admits {value!r}, which the release before does not read; list it and "
        f"hold it back in this release, with a `<column> <> ALL (ARRAY[...])` check or, for a list column, a "
        f"`NOT (<column> && ARRAY[...])` check whose values take the column's type, as in "
        f"`NOT (seats && ARRAY[3]::smallint[])`, and write it in the next"
        for (table, column), admission in sorted(admissions(after).items())
        if (old := old_admissions.get((table, column)))
        for value in sorted(admission.writable - old.listed)
    ]
