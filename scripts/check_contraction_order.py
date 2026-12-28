# ruff: noqa: T201 - this script's one job is to print the verdict of the check
"""Fail when the migrations since the newest release tag break the contraction order.

Git says which revision files that tag held; `skat.store.migrate` holds the rule.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from alembic.script import ScriptDirectory


from skat.store.migrate import (
    MIGRATIONS_DIRECTORY,
    contraction_order_defect,
    migration_scripts,
    unreleased_revisions,
)

REPOSITORY = Path(__file__).resolve().parent.parent
VERSIONS_PATH = (MIGRATIONS_DIRECTORY / "versions").relative_to(REPOSITORY).as_posix()
REVISION_LINE = re.compile(r"^revision\s*=\s*[\"'](\w+)[\"']", re.MULTILINE)


def _git(repository: Path, *arguments: str) -> str:
    executable = shutil.which("git") or sys.exit("check_contraction_order: git is not on the path")
    return subprocess.run(  # noqa: S603 - git with fixed arguments and a tag name git listed
        [executable, "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def newest_release_tag(repository: Path) -> str | None:
    tags = _git(repository, "tag", "--list", "v*", "--sort=-version:refname").split()
    return tags[0] if tags else None


def released_revisions(repository: Path, tag: str) -> set[str]:
    files = _git(repository, "ls-tree", "-r", "--name-only", tag, "--", VERSIONS_PATH).split("\n")
    return {
        match.group(1)
        for file in files
        if file.endswith(".py") and (match := REVISION_LINE.search(_git(repository, "show", f"{tag}:{file}")))
    }


def check(repository: Path, scripts: ScriptDirectory) -> int:
    tag = newest_release_tag(repository)
    if tag is None:
        print("No release tag v* is in this checkout, so the last release cannot be read; fetch the tags.")
        return 1
    released = released_revisions(repository, tag)
    defect = contraction_order_defect(scripts, released)
    if defect is None:
        count = len(unreleased_revisions(scripts, released))
        print(f"Contraction order holds: {count} unreleased migrations since release {tag}.")
        return 0
    print(f"Since release {tag}: {defect}")
    return 1


if __name__ == "__main__":
    sys.exit(check(REPOSITORY, migration_scripts()))
