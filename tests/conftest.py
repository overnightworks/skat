from hypothesis import HealthCheck, settings

# A property draws the same examples in every run and on every worker: no random seed, no example database on disk, and
# neither of the two checks that fail a test for the speed of the machine it runs on.
settings.register_profile(
    "skat",
    max_examples=25,
    derandomize=True,
    database=None,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("skat")

# The support packages are plugins so that pytest rewrites the assertions in their modules, and the fixtures that use
# them come from the plugin that follows them. `pytester` registers the fixture for the tests that run an inner pytest.
pytest_plugins = [
    "pytester",
    "tests.support",
    "tests.e2e.support",
    "tests.e2e.support.early_end",
    "tests.support.fixtures",
]
