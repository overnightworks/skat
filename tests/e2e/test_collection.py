from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

REPOSITORY_ROOT = Path(__file__).parents[2]
INNER_CONFTEST = "from tests.e2e.conftest import pytest_itemcollected\n"
MARKED = "import pytest\n\npytestmark = pytest.mark.e2e\n\n\ndef test_it():\n    pass\n"
UNMARKED = "def test_it():\n    pass\n"


def test_a_module_without_the_e2e_mark_fails_the_collection_naming_it(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("COVERAGE_PROCESS_CONFIG", raising=False)
    pytester.makeini(f"[pytest]\npythonpath = {REPOSITORY_ROOT} {REPOSITORY_ROOT / 'src'}\nmarkers = e2e\n")
    pytester.makeconftest(INNER_CONFTEST)
    pytester.makepyfile(test_marked=MARKED, test_unmarked=UNMARKED)

    result = pytester.runpytest_subprocess("-p", "no:cacheprovider")

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*test_unmarked.py has no e2e mark*"])


def test_marked_modules_collect(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("COVERAGE_PROCESS_CONFIG", raising=False)
    pytester.makeini(f"[pytest]\npythonpath = {REPOSITORY_ROOT} {REPOSITORY_ROOT / 'src'}\nmarkers = e2e\n")
    pytester.makeconftest(INNER_CONFTEST)
    pytester.makepyfile(test_marked=MARKED)

    result = pytester.runpytest_subprocess("-p", "no:cacheprovider")

    result.assert_outcomes(passed=1)
