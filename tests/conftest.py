# The support packages are plugins so that pytest rewrites the assertions in their modules, and the fixtures that use
# them come from the plugin that follows them. `pytester` registers the fixture for the tests that run an inner pytest.
pytest_plugins = [
    "pytester",
    "tests.support",
    "tests.e2e.support",
    "tests.e2e.support.early_end",
    "tests.support.fixtures",
]
