import pytest

from skat.store.migrate import declares_contraction
from tests.support.migrations import FixtureRevision, revisions_from, upgrade_to, write_revisions
from tests.support.schema_contractions import contractions, schema_facts

pytestmark = pytest.mark.integration

# The first revision written for a pod that may run beside an older release; the earlier ones contracted freely.
FIRST_CHECKED_REVISION = "0049"

# Postgres prints a CASE on a line of its own, so a newline follows the word that joins it to what stands before.
CASED = "CASE WHEN id > 5 THEN kept <> 'z' ELSE true END"
SCRATCH = (
    "CREATE TABLE other (id integer PRIMARY KEY)",
    "CREATE TABLE scratch (id integer PRIMARY KEY, name text, kept text NOT NULL DEFAULT 'x', other_id integer,"
    " status text, colour text, level integer, tags text[],"
    " CONSTRAINT scratch_status_is_known CHECK (status IN ('a', 'b')),"
    " CONSTRAINT scratch_colour_is_known CHECK (colour <> '' AND colour IN ('red', 'green', 'blue')),"
    " CONSTRAINT scratch_level_is_known CHECK (level IN (1, 2, 3)),"
    " CONSTRAINT scratch_tags_are_known CHECK (cardinality(tags) >= 1 AND tags <@ ARRAY['a', 'b']),"
    # `id > 0` holds only in one arm, and stands last there, where a cut that opened the OR would set it free.
    " CONSTRAINT scratch_named_or_ranked CHECK (name IS NULL OR (status IS NOT NULL AND id > 0)),"
    f" CONSTRAINT scratch_kept_is_known CHECK (kept IN ('x', 'y') AND {CASED}),"
    # `level > 0` holds only in the arm before the OR.
    f" CONSTRAINT scratch_ranked_or_cased CHECK (level > 0 AND name IS NULL OR {CASED}),"
    # `id < 100` stands only between the ANDs inside a CASE.
    " CONSTRAINT scratch_bounded_in_a_case"
    " CHECK (CASE WHEN id > 0 AND id < 100 AND name IS NULL THEN true ELSE false END),"
    # The CASE opens a condition in parentheses, where Postgres prints a newline before it too.
    f" CONSTRAINT scratch_either_beside_a_list CHECK (other_id IN (1, 2) AND ({CASED} OR id = 1)))",
    "CREATE UNIQUE INDEX scratch_other_while_kept ON scratch (other_id) WHERE kept = 'x'",
)


def replaced_check(name, condition):
    return f"ALTER TABLE scratch DROP CONSTRAINT {name}, ADD CONSTRAINT {name} CHECK ({condition})"


WIDEN_STATUS = replaced_check("scratch_status_is_known", "status IN ('a', 'b', 'c')")


CONTRACTING_STEPS = {
    "narrows a list that stands beside another condition": (
        replaced_check("scratch_colour_is_known", "colour <> '' AND colour IN ('red', 'green')"),
        "check",
    ),
    "narrows a list of numbers": (replaced_check("scratch_level_is_known", "level IN (1, 2)"), "check"),
    "adds a condition beside a list": (
        replaced_check(
            "scratch_colour_is_known", "colour <> '' AND colour <> 'x' AND colour IN ('red', 'green', 'blue')"
        ),
        "check",
    ),
    "requires of every row what only one arm of an OR required": ("ALTER TABLE scratch ADD CHECK (id > 0)", "check"),
    "requires of every row what only one arm before an OR CASE required": (
        "ALTER TABLE scratch ADD CHECK (level > 0)",
        "check",
    ),
    "requires of every row what stands between the ANDs inside a CASE": (
        "ALTER TABLE scratch ADD CHECK (id < 100)",
        "check",
    ),
    "drops a table": ("DROP TABLE other", "table other is dropped"),
    "drops a column": ("ALTER TABLE scratch DROP COLUMN name", "column name is dropped"),
    "changes a column type": ("ALTER TABLE scratch ALTER COLUMN name TYPE varchar(5)", "changes its type"),
    "makes a column NOT NULL": ("ALTER TABLE scratch ALTER COLUMN name SET NOT NULL", "becomes NOT NULL"),
    "adds a NOT NULL column without a default": (
        "ALTER TABLE scratch ADD COLUMN extra text NOT NULL",
        "NOT NULL without a default",
    ),
    "drops a server default": ("ALTER TABLE scratch ALTER COLUMN kept DROP DEFAULT", "server default"),
    "changes a server default": ("ALTER TABLE scratch ALTER COLUMN kept SET DEFAULT 'y'", "server default"),
    "adds a unique constraint": ("ALTER TABLE scratch ADD UNIQUE (name)", "unique constraint or index"),
    "adds a unique index": ("CREATE UNIQUE INDEX scratch_name ON scratch (name)", "unique constraint or index"),
    "adds an unconditional unique index beside a partial one on the same column": (
        "CREATE UNIQUE INDEX scratch_other ON scratch (other_id)",
        "unique constraint or index",
    ),
    "adds a check constraint": ("ALTER TABLE scratch ADD CHECK (length(name) > 1)", "check"),
    "adds a column with a list that is OR'd with an older column": (
        "ALTER TABLE scratch ADD COLUMN mode text, ADD CHECK (mode IN ('a', 'b') OR name IS NOT NULL)",
        "check",
    ),
    "adds a column with a check that is no list": (
        "ALTER TABLE scratch ADD COLUMN extra text, ADD CHECK (length(extra) > 1)",
        "check",
    ),
    "adds two columns with one check over both": (
        "ALTER TABLE scratch ADD COLUMN low integer, ADD COLUMN high integer, ADD CHECK (low <= high)",
        "check",
    ),
    "adds a column with a list that does not hold its default": (
        "ALTER TABLE scratch ADD COLUMN mode text DEFAULT 'c', ADD CHECK (mode IN ('a', 'b'))",
        "check",
    ),
    "adds a column with a default that differs from a listed value only in case": (
        "ALTER TABLE scratch ADD COLUMN mode text DEFAULT 'A', ADD CHECK (mode IN ('a', 'b'))",
        "check",
    ),
    "adds a column with a default that differs from a listed value only in whitespace": (
        "ALTER TABLE scratch ADD COLUMN mode text DEFAULT 'a ', ADD CHECK (mode IN ('a', 'b'))",
        "check",
    ),
    "adds a column with a default that is a fragment of a listed value with an escaped quote": (
        "ALTER TABLE scratch ADD COLUMN mode text DEFAULT 'it', ADD CHECK (mode IN ('it''s', 'x'))",
        "check",
    ),
    "adds a generated column with a list check": (
        "ALTER TABLE scratch ADD COLUMN mode text GENERATED ALWAYS AS (upper(name)) STORED, "
        "ADD CHECK (mode IN ('A', 'B'))",
        "check",
    ),
    "adds a column with a list and a default that is no plain literal": (
        "ALTER TABLE scratch ADD COLUMN mode text DEFAULT lower('A'), ADD CHECK (mode IN ('a', 'b'))",
        "check",
    ),
    "narrows a list of admitted values": (
        replaced_check("scratch_status_is_known", "status IN ('a')"),
        "check",
    ),
    "holds back a value that is already admitted": (
        "ALTER TABLE scratch ADD CONSTRAINT status_held_back CHECK (status <> ALL (ARRAY['a']))",
        "check",
    ),
    "replaces a list with a format a listed value misses": (
        replaced_check("scratch_status_is_known", "status ~ '^a$'"),
        "check",
    ),
    "replaces nothing with a format on a column that had no list": (
        "ALTER TABLE scratch ADD CONSTRAINT name_is_lower CHECK (name ~ '^[a-z]+$')",
        "check",
    ),
    "adds a foreign key": ("ALTER TABLE scratch ADD FOREIGN KEY (other_id) REFERENCES other (id)", "foreign key"),
    "changes the primary key": (
        "ALTER TABLE scratch DROP CONSTRAINT scratch_pkey, ADD PRIMARY KEY (kept)",
        "primary key",
    ),
}
EXPANDING_STEPS = {
    "adds a table": "CREATE TABLE added (id integer PRIMARY KEY)",
    "adds a nullable column": "ALTER TABLE scratch ADD COLUMN extra text",
    "adds a NOT NULL column with a default": "ALTER TABLE scratch ADD COLUMN extra text NOT NULL DEFAULT 'x'",
    "lets a column hold NULL": "ALTER TABLE scratch ALTER COLUMN kept DROP NOT NULL",
    "gives a column a default": "ALTER TABLE scratch ALTER COLUMN name SET DEFAULT 'y'",
    "widens a list of admitted values": WIDEN_STATUS,
    "widens a list and holds the new value back": (
        WIDEN_STATUS + ", ADD CONSTRAINT status_held_back CHECK (status <> ALL (ARRAY['c']))"
    ),
    "holds back a value that is not admitted yet": (
        "ALTER TABLE scratch ADD CONSTRAINT status_held_back CHECK (status <> ALL (ARRAY['z']))"
    ),
    "adds a NOT NULL column with a default that its list check holds": (
        "ALTER TABLE scratch ADD COLUMN mode text NOT NULL DEFAULT 'a', ADD CHECK (mode IN ('a', 'b'))"
    ),
    "adds a nullable column with a list check and no default": (
        "ALTER TABLE scratch ADD COLUMN mode text, ADD CHECK (mode IN ('a', 'b'))"
    ),
    "replaces a list with a format every listed value meets": replaced_check(
        "scratch_status_is_known", "status ~ '^[a-z]$'"
    ),
    "adds a plain index": "CREATE INDEX scratch_name ON scratch (name)",
    "widens a list that stands beside another condition": replaced_check(
        "scratch_colour_is_known", "colour <> '' AND colour IN ('red', 'green', 'blue', 'white')"
    ),
    "widens a list of numbers": replaced_check("scratch_level_is_known", "level IN (1, 2, 3, 4)"),
    "widens an array list and holds the new value back": (
        replaced_check("scratch_tags_are_known", "cardinality(tags) >= 1 AND tags <@ ARRAY['a', 'b', 'c']")
        + ", ADD CONSTRAINT tag_held_back CHECK (NOT (tags && ARRAY['c']))"
    ),
    "widens a list that stands before a CASE": replaced_check(
        "scratch_kept_is_known", f"kept IN ('x', 'y', 'w') AND {CASED}"
    ),
    "gives a CASE that stood beside a list a check of its own": (
        replaced_check("scratch_kept_is_known", "kept IN ('x', 'y')") + f", ADD CHECK ({CASED})"
    ),
    "gives a parenthesised CASE that stood beside a list a check of its own": (
        replaced_check("scratch_either_beside_a_list", "other_id IN (1, 2)") + f", ADD CHECK ({CASED} OR id = 1)"
    ),
}


def contractions_of_a_step_after(engine, directory, setup, step):
    """What `step` takes away from a schema that `setup` built, both applied as revisions through the real `env.py`."""
    write_revisions(directory, FixtureRevision("setup", setup), FixtureRevision("step", (step,)))
    upgrade_to(engine, "setup", extra_versions=directory)
    before = schema_facts(engine)
    upgrade_to(engine, "step", extra_versions=directory)
    return contractions(before, schema_facts(engine))


@pytest.mark.parametrize(("step", "named"), CONTRACTING_STEPS.values(), ids=CONTRACTING_STEPS.keys())
def test_the_check_catches_a_revision_that(engine, tmp_path, step, named):
    found = contractions_of_a_step_after(engine, tmp_path, SCRATCH, step)

    assert [each for each in found if named in each]


@pytest.mark.parametrize("step", EXPANDING_STEPS.values(), ids=EXPANDING_STEPS.keys())
def test_the_check_lets_a_revision_through_that(engine, tmp_path, step):
    assert contractions_of_a_step_after(engine, tmp_path, SCRATCH, step) == []


def test_every_revision_from_the_first_checked_one_on_only_expands_unless_it_declares_a_contraction(unmigrated_engine):
    steps = revisions_from(FIRST_CHECKED_REVISION)
    upgrade_to(unmigrated_engine, steps[0].down_revision)
    found = []

    for step in steps:
        before = schema_facts(unmigrated_engine)
        upgrade_to(unmigrated_engine, step.revision)
        if not declares_contraction(step):
            found.extend(f"{step.revision}: {each}" for each in contractions(before, schema_facts(unmigrated_engine)))

    assert found == []
