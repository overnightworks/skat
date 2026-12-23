"""The committed page build the tests serve.

It holds the files of the build's root that the app serves, a shell with one inline script, the three plain sign-in
pages of each language with their stylesheet, the font it references, the framed call sign-in page of each language
with a bootstrap script of its own and a module file it links, one immutable file, the chunk carrying the route
announcer markup, the version file and the `looks.json` of the default look and of a second look whose style no source
names; the objects of both are named by no source.
"""

import json
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from skat.web.look_manifests import LOOK_MANIFESTS_FILE
from skat.web.routes import BuiltPages, load_built_pages

if TYPE_CHECKING:
    from skat.web.words import Language

FIXTURE_DIRECTORY = Path(__file__).parent / "page_build_fixture"
# The SHA-256 of the fixture shell's one inline script, written out so no test derives it through production code.
FIXTURE_SCRIPT_HASH = "sha256-4LKaLFjkbG7q9xKX2UaD3tcSyvjsmzchYiSkLO5EkO8="
# The SHA-256 of the style text of the fixture chunk's route announcer, written out for the same reason.
ANNOUNCER_STYLE_HASH = "sha256-4Ko/a2xSVovnK+NHZgXVLdadpUbilwcSOx7rWnrn36U="
SIGN_IN_STYLESHEET = "/_app/immutable/assets/sign-in.css"
SIGN_IN_FONT = "/_app/immutable/assets/fixture-font.woff2"
# The SHA-256 of the one inline script of the fixture call page of each language.
CALL_PAGE_SCRIPT_HASHES: dict[Language, str] = {
    "de": "sha256-zDIxSY8t1OZk7xIXl+LTbtu+BlvisNbSIJcVZ+XQKvc=",
    "en": "sha256-1bK3WC9E32cp3YMD8pzAoRMJOoQqyDYwWzld82mgmOg=",
}
CALL_PAGE_MODULE = "/_app/immutable/entry/call.js"
IMMUTABLE_FILE = "/_app/immutable/x.js"
VERSION_FILE = "/_app/version.json"


class Announced(NamedTuple):
    styles: list[str]
    objects: list[str]


def announced_by(build: Path) -> Announced:
    """The styles and the objects the `looks.json` of `build` announces, each once, in the order of its entries; read as
    plain JSON, so no test derives them through production code."""
    entries = json.loads((build / LOOK_MANIFESTS_FILE).read_text())
    return Announced(
        styles=list(dict.fromkeys(entry["style"] for entry in entries)),
        objects=list(dict.fromkeys(announced for entry in entries for announced in entry["objects"])),
    )


def fixture_objects() -> list[str]:
    """The objects the fixture's `looks.json` announces."""
    return announced_by(FIXTURE_DIRECTORY).objects


def fixture_styles() -> list[str]:
    """The styles the fixture's `looks.json` announces."""
    return announced_by(FIXTURE_DIRECTORY).styles


def fixture_build_with_looks(directory: Path, text: str | None) -> Path:
    """A copy of the fixture build under `directory` whose `looks.json` holds `text`, or is missing for None."""
    build = directory / "build"
    shutil.copytree(FIXTURE_DIRECTORY, build)
    (build / LOOK_MANIFESTS_FILE).unlink()
    if text is not None:
        (build / LOOK_MANIFESTS_FILE).write_text(text)
    return build


def fixture_build_of_release(directory: Path, version: str) -> Path:
    """A copy of the fixture build under `directory` as the release `version`: its version file names it, and its shell
    preloads the immutable file, as a built shell does.
    """
    build = directory / f"release-{version}"
    shutil.copytree(FIXTURE_DIRECTORY, build)
    (build / VERSION_FILE.lstrip("/")).write_text(json.dumps({"version": version}))
    shell = build / "index.html"
    preload = f'<link rel="modulepreload" href="{IMMUTABLE_FILE}">'
    shell.write_text(shell.read_text().replace("</head>", f"{preload}</head>"))
    return build


def _served(path: Path, language: Language) -> bytes:
    return path.read_bytes().replace(b'<html lang="en">', f'<html lang="{language}">'.encode())


def served_page(name: str, language: Language) -> bytes:
    """A fixture sign-in page as the server serves it in a language, its built `lang` replaced by that language."""
    return _served(FIXTURE_DIRECTORY / language / name, language)


def served_shell(language: Language) -> bytes:
    """The fixture shell as the server serves it in a language."""
    return _served(FIXTURE_DIRECTORY / "index.html", language)


def fixture_pages() -> BuiltPages:
    """The fixture build loaded as the app loads its own, in the language the request's session and browser ask for."""
    return load_built_pages(FIXTURE_DIRECTORY)
