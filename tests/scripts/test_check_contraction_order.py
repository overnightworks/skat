"""Tests for the check that a release keeps the contraction order, against a temporary git repository."""

import subprocess
from typing import TYPE_CHECKING

import pytest

from scripts import check_contraction_order
from tests.support.migrations import FixtureRevision, revisions_with, write_revisions

if TYPE_CHECKING:
    from pathlib import Path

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


@pytest.fixture
def released_repository(tmp_path: Path) -> Path:
    """A repository whose tag v2026.1.1 holds Skat's own revisions."""
    repository = new_repository(tmp_path)
    _, released = revisions_with(tmp_path)
    release(repository, "v2026.1.1", released)
    return repository


@pytest.mark.parametrize(
    ("revisions", "exit_code"),
    [
        pytest.param((EXPANDING, CONTRACTING), 1, id="a contraction after an expansion is red"),
        pytest.param((CONTRACTING, EXPANDING), 0, id="a contraction first is green"),
    ],
)
def test_the_exit_code_follows_the_order_of_contraction_and_expansion(
    tmp_path: Path,
    released_repository: Path,
    capsys: pytest.CaptureFixture[str],
    revisions: tuple[FixtureRevision, ...],
    exit_code: int,
) -> None:
    assert check_after(tmp_path, *revisions) == exit_code

    printed = capsys.readouterr().out
    if exit_code:
        assert all(name in printed for name in ("v2026.1.1", "contract_one", "expand_one"))
    else:
        assert printed == ""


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
