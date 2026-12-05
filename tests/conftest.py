from pathlib import Path
from typing import TYPE_CHECKING

from scripts.shard_selection import select_shard

if TYPE_CHECKING:
    import pytest

# The support packages are plugins so that pytest rewrites the assertions in their modules, and the fixtures that use
# them come from the plugin that follows them. `pytester` registers the fixture for the tests that run an inner pytest.
pytest_plugins = ["pytester", "tests.support", "tests.e2e.support", "tests.support.fixtures"]

END_TO_END_DIRECTORY = Path(__file__).parent / "e2e"


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Shards the unit suite; the end-to-end conftest shards its own tests the same way."""
    select_shard(config, items, lambda path: not path.is_relative_to(END_TO_END_DIRECTORY))
