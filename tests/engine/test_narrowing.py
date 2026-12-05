import pytest

from skat.engine.narrowing import absent, instance_of, present


def test_present_gives_back_a_value_that_is_there() -> None:
    assert present(0) == 0


def test_present_raises_for_a_missing_value() -> None:
    with pytest.raises(AssertionError):
        present(None)


def test_instance_of_gives_back_a_value_of_the_kind() -> None:
    assert instance_of("text", str) == "text"


def test_instance_of_raises_for_a_value_of_another_kind() -> None:
    with pytest.raises(AssertionError):
        instance_of(1, str)


def test_absent_passes_for_a_missing_value() -> None:
    absent(None)


def test_absent_raises_for_a_value_that_is_there() -> None:
    with pytest.raises(AssertionError):
        absent(0)
