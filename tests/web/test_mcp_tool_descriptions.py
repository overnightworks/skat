"""Only the table read names the table answer's fields, and a move's version argument points at it."""

import json
import re
from typing import get_args

import pytest
from pydantic import BaseModel

from skat.web.ask_answer import AfterActAnswer
from skat.web.game_list import SeriesListAnswer
from skat.web.mcp import DECLARE_GAME_TOOL, READ_SERIES_LIST_TOOL, READ_TABLE_TOOL, TAKE_SKAT_TOOL
from skat.web.tables import TableAnswer
from tests.web.support.skat import issuer_skat

pytestmark = pytest.mark.integration

skat = pytest.fixture(name="skat")(issuer_skat)


def field_names_of(model: type[BaseModel]) -> set[str]:
    """Every field name of the model and of each model its fields hold, at any depth."""
    names = set(model.model_fields)
    for field in model.model_fields.values():
        for nested in models_in(field.annotation):
            names |= field_names_of(nested)
    return names


def models_in(annotation: object) -> list[type[BaseModel]]:
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return [annotation]
    return [model for argument in get_args(annotation) for model in models_in(argument)]


def backticked_names_in(text: str) -> set[str]:
    return {name for quoted in re.findall(r"`+([^`]+)`+", text) for name in quoted.split(".")}


def names_declared_in(schema: object) -> set[str]:
    """Every property name and token value the JSON schema declares, nested objects included."""
    if isinstance(schema, list):
        return {name for item in schema for name in names_declared_in(item)}
    if not isinstance(schema, dict):
        return set()
    own = set(schema.get("properties", {})) | set(schema.get("enum", [])) | {schema.get("const")} - {None}
    return own | {name for value in schema.values() for name in names_declared_in(value)}


def descriptions_in(schema: object, *, only_tokens: bool = False) -> list[str]:
    """Every description in the schema, nested objects included; only those of a token argument when asked."""
    if isinstance(schema, list):
        return [text for item in schema for text in descriptions_in(item, only_tokens=only_tokens)]
    if not isinstance(schema, dict):
        return []
    described = isinstance(schema.get("description"), str) and (not only_tokens or "enum" in schema)
    own = [schema["description"]] if described else []
    return own + [text for value in schema.values() for text in descriptions_in(value, only_tokens=only_tokens)]


class TestToolDescriptions:
    def test_only_read_table_names_a_field_of_the_table_answer(self, agent):
        answer = agent.offered_every_tool().request("tools/list")

        table_fields = field_names_of(TableAnswer) - field_names_of(AfterActAnswer)
        # The series list answer's own fields and kinds share names with the table's result.
        series_list_names = names_declared_in(SeriesListAnswer.model_json_schema())

        def own_names(tool):
            answer_names = series_list_names if tool["name"] == READ_SERIES_LIST_TOOL else set()
            return names_declared_in(tool["inputSchema"]) | answer_names

        naming = {
            tool["name"]: named
            for tool in answer.json()["result"]["tools"]
            if tool["name"] != READ_TABLE_TOOL
            and (named := backticked_names_in(json.dumps(tool)) & table_fields - own_names(tool))
        }
        assert naming == {}

    def test_a_version_argument_names_read_table_for_a_move_no_ask_offers(self, agent):
        answer = agent.offered_every_tool().request("tools/list")

        versions = [
            tool["inputSchema"]["properties"]["version"]["description"]
            for tool in answer.json()["result"]["tools"]
            if {"command_id", "version"} <= tool["inputSchema"]["properties"].keys()
        ]
        assert versions
        assert all(READ_TABLE_TOOL in description for description in versions)

    def test_a_token_argument_description_names_only_tokens_its_schema_accepts(self, agent):
        tools = agent.offered_every_tool().request("tools/list").json()["result"]["tools"]

        tool_names = {tool["name"] for tool in tools}
        naming = {
            tool["name"]: unknown
            for tool in tools
            if (
                unknown := {
                    name
                    for description in descriptions_in(tool["inputSchema"], only_tokens=True)
                    for name in backticked_names_in(description)
                }
                - names_declared_in(tool["inputSchema"])
                - tool_names
            )
        }
        assert naming == {}

    def test_no_argument_description_speaks_of_a_stored_token(self, agent):
        tools = agent.offered_every_tool().request("tools/list").json()["result"]["tools"]

        speaking = {
            tool["name"]
            for tool in tools
            for description in descriptions_in(tool["inputSchema"])
            if "stored token" in description
        }
        assert speaking == set()

    def test_declare_game_names_take_skat_as_the_step_after_which_hand_no_longer_holds(self, agent):
        tools = agent.offered_every_tool().request("tools/list").json()["result"]["tools"]

        description = next(tool["description"] for tool in tools if tool["name"] == DECLARE_GAME_TOOL)
        assert TAKE_SKAT_TOOL in description
