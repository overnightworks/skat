"""Tests for the check that a release keeps the contraction order, against a temporary git repository."""

import subprocess
from typing import TYPE_CHECKING

from scripts import check_contraction_order
from tests.support.migrations import FixtureRevision, revisions_with, write_revisions

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

EXPANDING = FixtureRevision("expand_one")
CONTRACTING = FixtureRevision("contract_one", contracts=True)


def git(repository: Path, *arguments: str) -> None:
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.org")
    subprocess.run(["git", "-C", str(repository), *identity, *arguments], check=True, capture_output=True)  # noqa: S603, S607 - fixed arguments


def release(repository: Path, tag: str, revisions: frozenset[str]) -> None:
    """Commits a tree holding a file for each revision and tags it."""
    versions = repository / check_contraction_order.VERSIONS_PATH
    versions.mkdir(parents=True, exist_ok=True)
    for revision in revisions:
        (versions / f"{revision}.py").write_text(f'revision = "{revision}"\n')
    git(repository, "add", ".")
    git(repository, "commit", "--allow-empty", "-m", tag)
    git(repository, "tag", tag)


def check_after(tmp_path: Path, *revisions: FixtureRevision) -> int:
    """The check of a checkout whose migrations are Skat's own followed by `revisions`."""
    versions = tmp_path / "unreleased"
    versions.mkdir()
    write_revisions(versions, *revisions)
    scripts, _ = revisions_with(versions)
    return check_contraction_order.check(tmp_path / "repository", scripts)


def new_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "repository"
    repository.mkdir()
    git(repository, "init", "-q")
    return repository


def test_a_contraction_after_an_expansion_exits_red_naming_the_tag_and_the_revisions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repository = new_repository(tmp_path)
    _, released = revisions_with(tmp_path)
    release(repository, "v2026.1.1", released)

    assert check_after(tmp_path, EXPANDING, CONTRACTING) == 1

    printed = capsys.readouterr().out
    assert all(name in printed for name in ("v2026.1.1", "contract_one", "expand_one"))


def test_a_contraction_first_exits_green(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    repository = new_repository(tmp_path)
    _, released = revisions_with(tmp_path)
    release(repository, "v2026.1.1", released)

    assert check_after(tmp_path, CONTRACTING, EXPANDING) == 0
    assert capsys.readouterr().out == ""


def test_a_checkout_without_a_release_tag_exits_red_asking_to_fetch_the_tags(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repository = new_repository(tmp_path)
    git(repository, "commit", "--allow-empty", "-m", "untagged")

    assert check_after(tmp_path) == 1
    assert "fetch the tags" in capsys.readouterr().out


def test_the_newest_tag_by_version_order_is_the_last_release(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repository = new_repository(tmp_path)
    _, released = revisions_with(tmp_path)
    release(repository, "v2026.1.10", released)
    release(repository, "v2026.1.9", frozenset())

    assert check_after(tmp_path, EXPANDING, CONTRACTING) == 1
    assert "v2026.1.10" in capsys.readouterr().out
