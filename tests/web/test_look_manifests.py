"""The server reads what the page build's looks announce at its start, and refuses a build whose `looks.json` it cannot
admit."""

import json

import pytest

from skat.table.look_ids import DEFAULT_TABLE_STYLE
from skat.table.reacting import Reaction
from skat.web.look_manifests import LOOK_MANIFESTS_FILE, LookManifestsRefusedError, read_look_manifests
from tests.support.page_build import FIXTURE_DIRECTORY, fixture_build_with_looks, fixture_objects, fixture_styles

pytestmark = pytest.mark.integration

LONGEST_ID = "a" * 32


def looks(*entries: dict[str, object]) -> str:
    return json.dumps(list(entries))


def default_look(*objects: str) -> dict[str, object]:
    return {"style": DEFAULT_TABLE_STYLE, "objects": list(objects)}


def test_the_fixture_build_reads_to_its_objects_each_once_in_the_order_of_its_entries():
    assert read_look_manifests(FIXTURE_DIRECTORY).objects == tuple(fixture_objects())


def test_the_fixture_build_reads_to_its_styles_in_the_order_of_its_entries():
    assert read_look_manifests(FIXTURE_DIRECTORY).styles == tuple(fixture_styles())


@pytest.mark.parametrize(
    "objects", [[LONGEST_ID], ["a-1"], []], ids=["an_id_of_32_characters", "an_id_with_a_hyphen_and_a_digit", "none"]
)
def test_an_id_the_pattern_admits_is_admitted(tmp_path, objects):
    build = fixture_build_with_looks(tmp_path, looks(default_look(*objects)))

    assert read_look_manifests(build).objects == tuple(objects)


@pytest.mark.parametrize(
    ("text", "cause"),
    [
        pytest.param(None, "cannot be read", id="a_missing_file"),
        pytest.param("not json", "no list of looks", id="text_that_is_no_json"),
        pytest.param('{"style": "x"}', "no list of looks", id="json_that_is_no_list"),
        pytest.param(looks({**default_look("a"), "names": []}), "no list of looks", id="an_unknown_key"),
        pytest.param(looks({"style": DEFAULT_TABLE_STYLE}), "no list of looks", id="a_missing_key"),
        pytest.param(looks(default_look("Bell")), "no list of looks", id="an_id_with_a_capital"),
        pytest.param(looks(default_look("1bell")), "no list of looks", id="an_id_that_starts_with_a_digit"),
        pytest.param(looks(default_look("bell\n")), "no list of looks", id="an_id_with_a_trailing_newline"),
        pytest.param(looks(default_look(LONGEST_ID + "a")), "no list of looks", id="an_id_of_33_characters"),
        pytest.param(looks(default_look("a"), default_look("b")), "names a style twice", id="a_style_twice"),
        pytest.param(looks({"style": "other", "objects": []}), "no entry for the default", id="no_default_style"),
        pytest.param(looks(default_look(Reaction.FIRE.value)), "an emote", id="an_object_that_is_an_emote"),
        pytest.param(looks(default_look("constructor")), "every JavaScript object has", id="the_object_constructor"),
    ],
)
def test_a_looks_file_the_server_cannot_admit_refuses_the_start_naming_the_file_the_cause_and_the_build_command(
    tmp_path, text, cause
):
    build = fixture_build_with_looks(tmp_path, text)

    with pytest.raises(LookManifestsRefusedError, match=cause) as refusal:
        read_look_manifests(build)

    assert LOOK_MANIFESTS_FILE in str(refusal.value)
    assert "make frontend" in str(refusal.value)
