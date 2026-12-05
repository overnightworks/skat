"""Narrows a type where the surrounding rules already rule the other case out."""


def present[Value](value: Value | None) -> Value:
    """The value, which the caller's rules guarantee is there; a missing one is a defect and raises."""
    if value is None:
        raise AssertionError
    return value


def instance_of[Value](value: object, kind: type[Value]) -> Value:
    """The value as `kind`, which the caller's rules guarantee it is; any other value is a defect and raises."""
    if not isinstance(value, kind):
        raise AssertionError
    return value


def absent(value: object) -> None:
    """Passes where the caller's rules guarantee the value is `None`; any other value is a defect and raises."""
    if value is not None:
        raise AssertionError
