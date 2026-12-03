"""What the page build's looks announce, which the server reads once at its start.

`make frontend` writes `looks.json` at the build's root: one entry per table style's look, with the style's id and the
ids of the objects the look draws. The server admits the styles at the style route and the objects at the throw route,
and relays and lists them as given, at every table whatever its style; it decides no drawing. A file the server cannot
read as the format below refuses the start, so a release whose build is broken never becomes ready.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Final

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from skat.table.look_ids import DEFAULT_TABLE_STYLE, LOOK_ID_PATTERN
from skat.table.reacting import Reaction
from skat.web.secret_files import StartRefusedError

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from pydantic.fields import FieldInfo

__all__ = [
    "LOOK_MANIFESTS_FILE",
    "LookManifests",
    "LookManifestsRefusedError",
    "admitting",
    "read_look_manifests",
]

LOOK_MANIFESTS_FILE: Final = "looks.json"

# The ids no object may take, with why. The page counts taps in a plain object keyed by the object's id, where
# `constructor`, the one member of `Object.prototype` that `LOOK_ID_PATTERN` admits, finds a member.
_BARRED_OBJECTS: Final = {
    **{emote.value: "an emote" for emote in Reaction},
    "constructor": "a member every JavaScript object has",
}

_LookId = Annotated[str, Field(pattern=LOOK_ID_PATTERN)]


class _LookManifest(BaseModel):
    """One look's entry of `looks.json`: its style and the objects it draws."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    style: _LookId
    objects: tuple[_LookId, ...]


_LOOK_MANIFEST_LIST: Final = TypeAdapter(list[_LookManifest])


class LookManifestsRefusedError(StartRefusedError):
    """The page build's `looks.json` is missing or is not what the server reads."""


@dataclass(frozen=True)
class LookManifests:
    """What the looks announce, in the manifests' order and each once: the styles a table may take and the objects a tap
    may set off."""

    styles: tuple[str, ...]
    objects: tuple[str, ...]


def read_look_manifests(build: Path) -> LookManifests:
    """Reads the build's `looks.json`; a file the server cannot admit refuses the start, naming the cause."""
    entries = _entries(build)
    styles = [entry.style for entry in entries]
    if len(set(styles)) != len(styles):
        raise _refused(build, "names a style twice")
    if DEFAULT_TABLE_STYLE not in styles:
        raise _refused(build, f"has no entry for the default style {DEFAULT_TABLE_STYLE}")
    objects = tuple(dict.fromkeys(announced for entry in entries for announced in entry.objects))
    if barred := next((announced for announced in objects if announced in _BARRED_OBJECTS), None):
        raise _refused(build, f"announces {barred}, {_BARRED_OBJECTS[barred]}, as an object")
    return LookManifests(styles=tuple(styles), objects=objects)


def admitting(ids: Sequence[str], noun: str) -> tuple[AfterValidator, FieldInfo]:
    """The metadata of a text field that refuses any text but one of `ids`, naming `noun` in the refusal, and lists
    exactly them as its JSON schema's `enum`; a body model reads it as `Annotated[str, *admitting(ids, noun)]`."""
    admitted = tuple(ids)

    def admit(text: str) -> str:
        if text not in admitted:
            raise ValueError(f"not a {noun} of this server: {text}")
        return text

    return AfterValidator(admit), Field(json_schema_extra={"enum": list(admitted)})


def _entries(build: Path) -> list[_LookManifest]:
    try:
        text = (build / LOOK_MANIFESTS_FILE).read_bytes()
    except OSError:
        raise _refused(build, "cannot be read") from None
    try:
        return _LOOK_MANIFEST_LIST.validate_json(text)
    except ValidationError as refusal:
        first = refusal.errors(include_input=False)[0]
        raise _refused(build, f"is no list of looks ({'.'.join(map(str, first['loc']))}: {first['msg']})") from None


def _refused(build: Path, cause: str) -> LookManifestsRefusedError:
    return LookManifestsRefusedError(
        f"The page build under {build} is refused: {LOOK_MANIFESTS_FILE} {cause}; run make frontend"
    )
