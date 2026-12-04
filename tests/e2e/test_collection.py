import pytest

from tests.e2e.support.inner_pytest import run_inner_pytest

pytestmark = pytest.mark.e2e

INNER_CONFTEST = "from tests.e2e.conftest import pytest_itemcollected\n"
MARKED = "import pytest\n\npytestmark = pytest.mark.e2e\n\n\ndef test_it():\n    pass\n"
UNMARKED = "def test_it():\n    pass\n"


def test_a_module_without_the_e2e_mark_fails_the_collection_naming_it(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run_inner_pytest(pytester, monkeypatch, INNER_CONFTEST, test_marked=MARKED, test_unmarked=UNMARKED)

    assert result.ret == pytest.ExitCode.USAGE_ERROR
    result.stderr.fnmatch_lines(["*test_unmarked.py has no e2e mark*"])


def test_marked_modules_collect(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> None:
    result = run_inner_pytest(pytester, monkeypatch, INNER_CONFTEST, test_marked=MARKED)

    result.assert_outcomes(passed=1)
