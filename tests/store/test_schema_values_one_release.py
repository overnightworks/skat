import re
import subprocess

import pytest
from sqlalchemy import CheckConstraint

from skat.store.migrate import MIGRATIONS_DIRECTORY
from skat.store.tables import metadata
from tests.support.migrations import FixtureRevision, has_revision, upgrade_to, write_revisions
from tests.support.schema_contractions import admissions, schema_facts, unreadable_by_the_release_before

pytestmark = pytest.mark.integration

RELEASE_TAG_PATTERN = "v*"
VERSIONS = "versions"
REVISION_LINE = re.compile(r'^revision = "(?P<revision>\w+)"$', re.MULTILINE)
DOWN_REVISION_LINE = re.compile(r'^down_revision = "(?P<revision>\w+)"$', re.MULTILINE)

LISTS_A_AND_B = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, status text, ending text,"
    " CONSTRAINT scratch_status_is_known CHECK (status IN ('a', 'b')))",
)
LISTS_A_B_AND_C_HELD_BACK = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, status text, ending text,"
    " CONSTRAINT scratch_status_is_known CHECK (status IN ('a', 'b', 'c')),"
    " CONSTRAINT status_held_back CHECK (status <> ALL (ARRAY['c'])))",
)
WIDEN = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_status_is_known,"
    " ADD CONSTRAINT scratch_status_is_known CHECK (status IN ('a', 'b', 'c'))"
)
HOLD_BACK_C = "ALTER TABLE scratch ADD CONSTRAINT status_held_back CHECK (status <> ALL (ARRAY['c']))"
DROP_THE_HOLD_BACK = "ALTER TABLE scratch DROP CONSTRAINT status_held_back"
# `status <> 'c'` inside an OR says nothing about what a release may write.
ONLY_CONDITIONALLY_NOT_C = (
    "ALTER TABLE scratch ADD CONSTRAINT status_not_c_unless CHECK (status <> 'c' OR ending = 'x')"
)

LISTS_TAGS_A_AND_B = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, tags text[],"
    " CONSTRAINT scratch_tags_are_known CHECK (tags <@ ARRAY['a', 'b']))",
)
WIDEN_TAGS = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_tags_are_known,"
    " ADD CONSTRAINT scratch_tags_are_known CHECK (tags <@ ARRAY['a', 'b', 'c'])"
)
# A second list on one column leaves only the values both admit.
ALSO_LISTS_A_B_AND_C = (
    "ALTER TABLE scratch ADD CONSTRAINT scratch_status_is_also_known CHECK (status IN ('a', 'b', 'c'))",
)

LISTS_TAGS_A_AND_B_BESIDE_A_CONDITION = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, tags text[],"
    " CONSTRAINT scratch_tags_are_known CHECK (cardinality(tags) >= 1 AND tags <@ ARRAY['a', 'b']))",
)
WIDEN_TAGS_BESIDE_A_CONDITION = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_tags_are_known,"
    " ADD CONSTRAINT scratch_tags_are_known CHECK (cardinality(tags) >= 1 AND tags <@ ARRAY['a', 'b', 'c'])"
)
HOLD_BACK_TAG_C = "ALTER TABLE scratch ADD CONSTRAINT tag_held_back CHECK (NOT (tags && ARRAY['c']))"

LISTS_LEVELS_1_AND_2 = ("CREATE TABLE scratch (id integer PRIMARY KEY, level integer CHECK (level IN (1, 2)))",)
WIDEN_LEVELS = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_level_check,"
    " ADD CONSTRAINT scratch_level_check CHECK (level IN (1, 2, 3))"
)

LISTS_SEATS_1_AND_2 = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, seats smallint[], CONSTRAINT scratch_seats_are_seats"
    " CHECK (seats <@ ARRAY[1, 2]::smallint[] AND array_position(seats, NULL) IS NULL))",
)
WIDEN_SEATS = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_seats_are_seats, ADD CONSTRAINT scratch_seats_are_seats"
    " CHECK (seats <@ ARRAY[1, 2, 3]::smallint[] AND array_position(seats, NULL) IS NULL)"
)
HOLD_BACK_SEAT_3 = "ALTER TABLE scratch ADD CONSTRAINT seat_held_back CHECK (NOT (seats && ARRAY[3]::smallint[]))"

# The list holds only in one arm: it says nothing about every row.
LISTS_A_AND_B_IN_AN_ARM_OF_AN_OR = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, kind text, status text, CONSTRAINT scratch_status_is_known"
    " CHECK (kind IS NULL OR (id > 0 AND status IN ('a', 'b'))))",
)
WIDEN_IN_THE_ARM = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_status_is_known, ADD CONSTRAINT scratch_status_is_known"
    " CHECK (kind IS NULL OR (id > 0 AND status IN ('a', 'b', 'c')))"
)

# Postgres prints a CASE on a line of its own, so a newline follows the AND before it.
LISTS_A_AND_B_BEFORE_A_CASE = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, status text, CONSTRAINT scratch_status_is_known"
    " CHECK (status IN ('a', 'b') AND CASE WHEN id > 5 THEN status <> 'a' ELSE true END))",
)
WIDEN_BEFORE_THE_CASE = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_status_is_known, ADD CONSTRAINT scratch_status_is_known"
    " CHECK (status IN ('a', 'b', 'c') AND CASE WHEN id > 5 THEN status <> 'a' ELSE true END)"
)

# The words and the bracket inside the quoted text join and nest nothing.
LISTS_A_AND_B_BESIDE_A_QUOTED_TEXT = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, status text, ending text,"
    " CONSTRAINT scratch_status_is_known CHECK (ending <> 'x AND y OR (' AND status IN ('a', 'b')))",
)
WIDEN_BESIDE_THE_QUOTED_TEXT = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_status_is_known, ADD CONSTRAINT scratch_status_is_known"
    " CHECK (ending <> 'x AND y OR (' AND status IN ('a', 'b', 'c'))"
)
# The list stands between two ANDs of a CASE: it says nothing about every row.
LISTS_A_AND_B_BETWEEN_THE_ANDS_OF_A_CASE = (
    "CREATE TABLE scratch (id integer PRIMARY KEY, status text, CONSTRAINT scratch_status_is_known"
    " CHECK (CASE WHEN id > 0 AND status IN ('a', 'b') AND id < 100 THEN true ELSE false END))",
)
WIDEN_INSIDE_THE_CASE = (
    "ALTER TABLE scratch DROP CONSTRAINT scratch_status_is_known, ADD CONSTRAINT scratch_status_is_known"
    " CHECK (CASE WHEN id > 0 AND status IN ('a', 'b', 'c') AND id < 100 THEN true ELSE false END)"
)

STEPS_AFTER_THE_RELEASE_BEFORE = {
    "widens a list without a hold-back": (LISTS_A_AND_B, (WIDEN,), "status"),
    "widens an array list without a hold-back": (LISTS_TAGS_A_AND_B, (WIDEN_TAGS,), "tags"),
    "adds a second, wider list on a column the first list narrows": (LISTS_A_AND_B, ALSO_LISTS_A_B_AND_C, None),
    "widens a list and holds the new value back": (LISTS_A_AND_B, (WIDEN, HOLD_BACK_C), None),
    "widens a list beside an OR check that holds a <>": (LISTS_A_AND_B, (WIDEN, ONLY_CONDITIONALLY_NOT_C), "status"),
    "drops the hold-back the release before carried": (LISTS_A_B_AND_C_HELD_BACK, (DROP_THE_HOLD_BACK,), None),
    "widens a list again in the release that drops the hold-back": (
        LISTS_A_B_AND_C_HELD_BACK,
        (
            DROP_THE_HOLD_BACK,
            "ALTER TABLE scratch DROP CONSTRAINT scratch_status_is_known,"
            " ADD CONSTRAINT scratch_status_is_known CHECK (status IN ('a', 'b', 'c', 'd'))",
        ),
        "'d'",
    ),
    "widens an array list beside a condition": (
        LISTS_TAGS_A_AND_B_BESIDE_A_CONDITION,
        (WIDEN_TAGS_BESIDE_A_CONDITION,),
        "tags",
    ),
    "widens an array list beside a condition and holds the new value back": (
        LISTS_TAGS_A_AND_B_BESIDE_A_CONDITION,
        (WIDEN_TAGS_BESIDE_A_CONDITION, HOLD_BACK_TAG_C),
        None,
    ),
    "widens a list of numbers": (LISTS_LEVELS_1_AND_2, (WIDEN_LEVELS,), "'3'"),
    "widens an array of numbers and holds the new value back": (
        LISTS_SEATS_1_AND_2,
        (WIDEN_SEATS, HOLD_BACK_SEAT_3),
        None,
    ),
    "widens a list inside an arm of an OR": (LISTS_A_AND_B_IN_AN_ARM_OF_AN_OR, (WIDEN_IN_THE_ARM,), None),
    "widens a list that stands before a CASE": (LISTS_A_AND_B_BEFORE_A_CASE, (WIDEN_BEFORE_THE_CASE,), "status"),
    "widens a list beside a quoted text that holds joining words and a bracket": (
        LISTS_A_AND_B_BESIDE_A_QUOTED_TEXT,
        (WIDEN_BESIDE_THE_QUOTED_TEXT,),
        "status",
    ),
    "widens a list between the ANDs inside a CASE": (
        LISTS_A_AND_B_BETWEEN_THE_ANDS_OF_A_CASE,
        (WIDEN_INSIDE_THE_CASE,),
        None,
    ),
}


@pytest.mark.parametrize(
    ("setup", "steps", "named"), STEPS_AFTER_THE_RELEASE_BEFORE.values(), ids=STEPS_AFTER_THE_RELEASE_BEFORE.keys()
)
def test_a_revision_that(engine, tmp_path, setup, steps, named):
    write_revisions(tmp_path, FixtureRevision("release_before", setup), FixtureRevision("next_release", steps))
    upgrade_to(engine, "release_before", extra_versions=tmp_path)
    before = schema_facts(engine)
    upgrade_to(engine, "next_release", extra_versions=tmp_path)

    found = unreadable_by_the_release_before(before, schema_facts(engine))

    assert found == [] if named is None else found and all(named in each for each in found)


def test_the_checks_at_head_equal_those_of_a_database_built_from_the_metadata(engine, unmigrated_engine):
    metadata.create_all(unmigrated_engine)

    migrated, built = (
        {table: facts.conditions for table, facts in schema_facts(each).items()} for each in (engine, unmigrated_engine)
    )

    assert migrated == built


def test_every_column_whose_values_a_check_lists_has_an_admission_at_head(engine):
    listed = {
        (table.name, column.name)
        for table in metadata.tables.values()
        for check in table.constraints
        # A list inside an arm of an OR is none.
        if isinstance(check, CheckConstraint) and " OR " not in str(check.sqltext)
        for column in table.columns
        if re.search(rf"\b{column.name} (IN \(|<@ )", str(check.sqltext))
    }

    assert set(admissions(schema_facts(engine))) == listed


def _git(*arguments: str) -> str:
    finished = subprocess.run(  # noqa: S603 - git with the test's own arguments
        ["git", *arguments],
        cwd=MIGRATIONS_DIRECTORY,
        capture_output=True,
        text=True,
        check=False,
    )
    if finished.returncode:
        pytest.fail(f"git {' '.join(arguments)} failed: {finished.stderr.strip()}")
    return finished.stdout


def newest_of(tags: list[str]) -> str:
    """The newest release tag by version sort, `vYYYY.MM.DD.N` with N of any length."""
    if not tags:
        pytest.fail(
            "no release tag `v*` is fetched; fetch the newest with "
            "`git fetch --depth=1 origin tag $(git ls-remote --tags --refs --sort=-v:refname origin 'v*' | "
            "head -n 1 | sed 's|.*refs/tags/||')`"
        )
    return max(tags, key=lambda tag: [int(part) for part in tag.removeprefix("v").split(".")])


def require_revision(revision: str, tag: str) -> None:
    if not has_revision(revision):
        pytest.fail(f"this branch lacks revision {revision} of release {tag}; merge main into it")


def newest_revision_of(tag: str) -> str:
    """The revision no other migration of the release `tag` follows, read from the tag's own files."""
    files = _git("ls-tree", "--name-only", tag, f"{VERSIONS}/").split()
    contents = [_git("show", f"{tag}:./{name}") for name in files if name.endswith(".py")]
    revisions = {REVISION_LINE.search(each)["revision"] for each in contents if REVISION_LINE.search(each)}
    followed = {DOWN_REVISION_LINE.search(each)["revision"] for each in contents if DOWN_REVISION_LINE.search(each)}
    (newest,) = revisions - followed
    return newest


def test_a_release_writes_only_values_the_newest_release_tag_reads(unmigrated_engine, engine):
    tag = newest_of(_git("tag", "--list", RELEASE_TAG_PATTERN).split())
    revision = newest_revision_of(tag)
    require_revision(revision, tag)
    upgrade_to(unmigrated_engine, revision)

    found = unreadable_by_the_release_before(schema_facts(unmigrated_engine), schema_facts(engine))

    assert found == []


def test_the_newest_tag_is_found_by_version_not_by_text():
    assert newest_of(["v2026.11.9.2", "v2026.11.19.1", "v2026.11.19.10", "v2026.11.19.9"]) == "v2026.11.19.10"


def test_a_missing_release_tag_fails_saying_what_to_fetch():
    with pytest.raises(pytest.fail.Exception, match="git fetch --depth=1 origin tag"):
        newest_of([])


def test_a_branch_lacking_the_tags_revision_fails_saying_to_merge_main():
    with pytest.raises(pytest.fail.Exception, match="merge main"):
        require_revision("not-a-revision", "v2026.11.19.1")
