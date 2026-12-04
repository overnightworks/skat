"""An inner pytest run that probes a plugin of this suite in a fresh directory."""

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pytest

REPOSITORY_ROOT = Path(__file__).parents[3]


def run_inner_pytest(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch, conftest: str, **modules: str
) -> pytest.RunResult:
    # The inner run is a probe of the plugin, not a measured process; its cwd is not the repository's, so the
    # configuration the coverage patch hands down would measure the repository without its omit.
    monkeypatch.delenv("COVERAGE_PROCESS_CONFIG", raising=False)
    pytester.makeini(f"[pytest]\npythonpath = {REPOSITORY_ROOT} {REPOSITORY_ROOT / 'src'}\nmarkers = e2e\n")
    pytester.makeconftest(conftest)
    pytester.makepyfile(**modules)
    return pytester.runpytest_subprocess("-p", "no:cacheprovider")
