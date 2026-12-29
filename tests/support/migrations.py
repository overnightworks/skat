import os
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from sqlalchemy import column, delete, insert, select, table, text, update
from sqlalchemy.types import NullType

from skat.store.migrate import MIGRATIONS_DIRECTORY, migrate
from skat.store.schema import serving_revisions
from tests.support.skat_process import CHECKOUT_SOURCE

if TYPE_CHECKING:
    from pathlib import Path


def _config(extra_versions: Path | None = None) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    if extra_versions is not None:
        config.set_main_option("path_separator", "os")
        config.set_main_option(
            "version_locations", os.pathsep.join([str(MIGRATIONS_DIRECTORY / "versions"), str(extra_versions)])
        )
    return config


def head_revision():
    """The newest revision of Skat's own migrations."""
    return ScriptDirectory.from_config(_config()).get_current_head()


def scripts_with(extra_versions: Path) -> ScriptDirectory:
    """The scripts of Skat's own migrations extended by the revision files in `extra_versions`."""
    return ScriptDirectory.from_config(_config(extra_versions))


def released_revisions() -> frozenset[str]:
    """The revisions Skat's own migrations hold, which stand for those of a release."""
    return frozenset(each.revision for each in ScriptDirectory.from_config(_config()).walk_revisions())


def revisions_with(extra_versions: Path) -> tuple[ScriptDirectory, frozenset[str]]:
    """`scripts_with(extra_versions)` and `released_revisions()`."""
    return scripts_with(extra_versions), released_revisions()


def revision_before_head():
    """The revision the newest migration comes after."""
    scripts = ScriptDirectory.from_config(_config())
    return scripts.get_revision(scripts.get_current_head()).down_revision


def revisions_from(first: str):
    """The real revision `first` and every one after it, the oldest first."""
    scripts = ScriptDirectory.from_config(_config())
    newest_first = list(scripts.walk_revisions())
    return list(reversed(newest_first[: [each.revision for each in newest_first].index(first) + 1]))


def has_revision(revision: str) -> bool:
    """Whether the chain of Skat's own migrations holds `revision`."""
    try:
        return ScriptDirectory.from_config(_config()).get_revision(revision) is not None
    except CommandError:
        return False


def upgrade_to(engine, revision, operator_account_id=None, *, extra_versions: Path | None = None):
    """Applies the steps up to `revision` through the real `env.py`; `extra_versions` names a directory of further
    revision files, which `write_revisions` fills, that extend the real ones.
    """
    _run(command.upgrade, engine, revision, operator_account_id, extra_versions)


def downgrade_to(engine, revision):
    """Reverts the steps down to `revision` through the real `env.py`."""
    _run(command.downgrade, engine, revision)


def _run(step, engine, revision, operator_account_id=None, extra_versions: Path | None = None):
    config = _config(extra_versions)
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        config.attributes["operator_account_id"] = operator_account_id
        step(config, revision)


@dataclass(frozen=True)
class FixtureRevision:
    revision: str
    statements: tuple[str, ...] = ()
    contracts: bool = False


def write_revisions(directory: Path, *revisions: FixtureRevision) -> None:
    """Writes the revisions as a chain that continues the real one, in the order given."""
    down_revision = head_revision()
    for each in revisions:
        calls = "".join(f"    op.execute({statement!r})\n" for statement in each.statements) or "    pass\n"
        (directory / f"{each.revision}.py").write_text(
            f"from alembic import op\n\nrevision = {each.revision!r}\ndown_revision = {down_revision!r}\n"
            f"CONTRACTS = {each.contracts!r}\n\n\ndef upgrade() -> None:\n{calls}"
        )
        down_revision = each.revision


def release_source(directory: Path, *revisions: FixtureRevision) -> Path:
    """The source tree of a release that ships `revisions` after this checkout's migrations, as a copy of this
    checkout's, so that a process runs it as that release's code with that release's head.
    """
    source = directory / "src"
    shutil.copytree(CHECKOUT_SOURCE, source, ignore=shutil.ignore_patterns("__pycache__"))
    write_revisions(source / "skat" / "store" / "migrations" / "versions", *revisions)
    return source


def applied_revisions(engine) -> set[str]:
    """The revisions Alembic holds the database at."""
    with engine.connect() as connection:
        return set(connection.execute(text("SELECT version_num FROM alembic_version")).scalars())


def served_revisions(engine) -> set[str]:
    with engine.connect() as connection:
        return set(connection.execute(select(serving_revisions.c.revision)).scalars())


def serve_only(engine, *revisions):
    """Makes the database list exactly these revisions as served."""
    with engine.begin() as connection:
        connection.execute(delete(serving_revisions))
        if revisions:
            connection.execute(insert(serving_revisions), [{"revision": revision} for revision in revisions])


def held_at(engine, revision, *statements):
    """The engine migrated to the revision, holding the rows the statements insert."""
    upgrade_to(engine, revision)
    with engine.begin() as connection:
        for statement in statements:
            connection.execute(statement)
    return engine


def migrated_from(engine, revision, *statements):
    """The engine migrated to the head from a store that held the given rows at the revision."""
    migrate(held_at(engine, revision, *statements))
    return engine


def run_in_transaction(engine, statement):
    with engine.begin() as connection:
        connection.execute(statement)


def only_row(engine, statement):
    with engine.connect() as connection:
        return tuple(connection.execute(statement).one())


def table_of(name: str, *columns: str):
    """The table `name` with `columns`, for a statement whose table or columns vary over cases."""
    return table(name, *(column(each, NullType) for each in columns))


def insert_of(name: str, *rows):
    """The insert into the table `name` of `rows`, each of which maps the same columns to their values."""
    return insert(table_of(name, *rows[0])).values(list(rows))


def update_of(name: str, values):
    """The update of every row of the table `name` to `values`, by column."""
    return update(table_of(name, *values)).values(values)


def select_of(name: str, *columns: str):
    """The select of `columns` from the table `name`, or of every column it has when none is named."""
    chosen = table_of(name, *columns)
    return select(*chosen.c) if columns else select(text("*")).select_from(chosen)


def list_row(**changed):
    columns = {
        "table_id": "t",
        "ordinal": 1,
        "seat_1_account": "account-anna",
        "seat_2_account": "account-ben",
        "seat_3_account": "account-cleo",
        "declarer_seat": 1,
        "game": "kreuz",
        "hand": False,
        "ouvert": False,
        "announcement": "none",
        "schneider": True,
        "schwarz": False,
        "matadors_mit": True,
        "matadors_count": 2,
        "won": True,
        "bid": 18,
        "game_value": 48,
        "settled_value": 48,
        "score": 48,
        "declarer_points": 95,
        **changed,
    }
    return insert_of("game_list", columns)


def ramsch_list_row(**changed):
    columns = {
        "table_id": "t",
        "ordinal": 1,
        "seat_1_account": "account-anna",
        "seat_2_account": "account-ben",
        "seat_3_account": "account-cleo",
        "kind": "ramsch",
        "seat_1_points": 47,
        "seat_2_points": 40,
        "seat_3_points": 33,
        "seat_1_score": -47,
        "seat_2_score": 0,
        "seat_3_score": 0,
        "jungfrau": False,
        **changed,
    }
    return insert_of("game_list", columns)
