"""Tests for the generator that writes the browser's typed copy of the Python paths."""

import json
import re
from enum import StrEnum
from typing import TYPE_CHECKING, Annotated, Literal

import pytest
from agents.calling import ControlOutcome, ControlRefusal, OfferState
from pydantic import BaseModel, Field, RootModel

from scripts import generate_wire
from skat.engine.bidding import VALID_BIDS
from skat.engine.cards import DECK, Card, Suit
from skat.engine.games import GameKind, Trump
from skat.engine.kontra import Word
from skat.engine.ramsch import RAMSCH_PLAYS_AS
from skat.engine.tricks import ALL_POINTS
from skat.engine.value import Level
from skat.table.asking import ASK_AGAIN_AFTER
from skat.table.auction import AuctionAction
from skat.table.awaiting import WaitingCase
from skat.table.look_ids import DEFAULT_TABLE_STYLE
from skat.table.records import (
    SERIES_LENGTH_DEFAULT,
    SERIES_LENGTH_MAX,
    SERIES_LENGTH_MIN,
    SERIES_LENGTH_STEP,
    TABLE_ID_PATTERN,
    EndReason,
    RamschOccasion,
)
from skat.table.rule_sets import SWITCH_ON_OPTIONS
from skat.table.rules import CHAIRS_PER_TABLE
from skat.web.auction import (
    TABLE_AUCTION_BID_SUFFIX,
    TABLE_AUCTION_HOLD_SUFFIX,
    TABLE_AUCTION_PASS_SUFFIX,
    TABLE_AUCTION_PLAY_SUFFIX,
)
from skat.web.call import CALL_ORIGIN_PATH, TABLE_PERSON_KEYS_SUFFIX
from skat.web.constants import (
    ACCOUNT_CONSOLE_PATH,
    ACCOUNT_PATH,
    AUTH_SESSION_PATH,
    AUTH_START_PATH,
    CALL_MODE,
    CALL_SIGN_IN_PATH,
    LOGIN_PATH,
    LOGOUT_PATH,
    MODE_QUERY_NAME,
    NO_ACCESS_PATH,
    VERSION_FILE_PATH,
)
from skat.web.declaration_tokens import GAME_TOKENS, AnnouncementToken, GameToken
from skat.web.declaring import (
    TABLE_DECLARING_DECLARE_SUFFIX,
    TABLE_DECLARING_PUT_BACK_SUFFIX,
    TABLE_DECLARING_TAKE_SUFFIX,
)
from skat.web.game_list import TABLE_LIST_SUFFIX
from skat.web.kontra import TABLE_KONTRA_SUFFIX
from skat.web.lobby import LOBBY_EVENTS_PATH
from skat.web.nudging import TABLE_NUDGE_SUFFIX
from skat.web.playing import (
    TABLE_CARD_SUFFIX,
    TABLE_GIVE_UP_AGREE_SUFFIX,
    TABLE_GIVE_UP_DECLINE_SUFFIX,
    TABLE_GIVE_UP_SUFFIX,
)
from skat.web.ready import TABLE_READY_SUFFIX
from skat.web.rule_sets import RULE_SETS_PATH
from skat.web.table_options import options_answer_of
from skat.web.table_tokens import (
    RANK_TOKENS,
    SUIT_TOKENS,
    AwaitingToken,
    PositionToken,
    RankToken,
    StageToken,
    SuitToken,
)
from skat.web.tables import (
    TABLE_PAGE_PREFIX,
    TABLES_PATH,
)

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.integration


def test_main_check_committed_wire_module_exits_clean() -> None:
    assert generate_wire.main(["--check"]) == 0


def test_main_check_prints_how_many_generated_names_it_judged(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        generate_wire, "render", lambda: "export const BIDS = [\n    18,\n] as const;\nexport type Bid = number;\n"
    )
    generate_wire.main([], root=tmp_path)

    generate_wire.main(["--check"], root=tmp_path)

    (line,) = capsys.readouterr().out.splitlines()
    assert "2 generated names" in line


def test_render_names_every_path_the_page_uses() -> None:
    rendered = generate_wire.render()

    for name, path in [
        ("AUTH_START_PATH", AUTH_START_PATH),
        ("AUTH_SESSION_PATH", AUTH_SESSION_PATH),
        ("LOGIN_PATH", LOGIN_PATH),
        ("LOGOUT_PATH", LOGOUT_PATH),
        ("ACCOUNT_PATH", ACCOUNT_PATH),
        ("VERSION_FILE_PATH", VERSION_FILE_PATH),
        ("CALL_ORIGIN_PATH", CALL_ORIGIN_PATH),
        ("TABLE_PERSON_KEYS_SUFFIX", TABLE_PERSON_KEYS_SUFFIX),
        ("ACCOUNT_CONSOLE_PATH", ACCOUNT_CONSOLE_PATH),
        ("TABLES_PATH", TABLES_PATH),
        ("RULE_SETS_PATH", RULE_SETS_PATH),
        ("TABLE_PAGE_PREFIX", TABLE_PAGE_PREFIX),
        ("TABLE_DECLARING_TAKE_SUFFIX", TABLE_DECLARING_TAKE_SUFFIX),
        ("TABLE_DECLARING_PUT_BACK_SUFFIX", TABLE_DECLARING_PUT_BACK_SUFFIX),
        ("TABLE_DECLARING_DECLARE_SUFFIX", TABLE_DECLARING_DECLARE_SUFFIX),
        ("TABLE_AUCTION_BID_SUFFIX", TABLE_AUCTION_BID_SUFFIX),
        ("TABLE_AUCTION_HOLD_SUFFIX", TABLE_AUCTION_HOLD_SUFFIX),
        ("TABLE_AUCTION_PASS_SUFFIX", TABLE_AUCTION_PASS_SUFFIX),
        ("TABLE_AUCTION_PLAY_SUFFIX", TABLE_AUCTION_PLAY_SUFFIX),
        ("TABLE_CARD_SUFFIX", TABLE_CARD_SUFFIX),
        ("TABLE_GIVE_UP_SUFFIX", TABLE_GIVE_UP_SUFFIX),
        ("TABLE_GIVE_UP_AGREE_SUFFIX", TABLE_GIVE_UP_AGREE_SUFFIX),
        ("TABLE_GIVE_UP_DECLINE_SUFFIX", TABLE_GIVE_UP_DECLINE_SUFFIX),
        ("TABLE_KONTRA_SUFFIX", TABLE_KONTRA_SUFFIX),
        ("TABLE_LIST_SUFFIX", TABLE_LIST_SUFFIX),
        ("TABLE_NUDGE_SUFFIX", TABLE_NUDGE_SUFFIX),
        ("TABLE_READY_SUFFIX", TABLE_READY_SUFFIX),
        ("LOBBY_EVENTS_PATH", LOBBY_EVENTS_PATH),
        ("NO_ACCESS_PATH", NO_ACCESS_PATH),
        ("CALL_SIGN_IN_PATH", CALL_SIGN_IN_PATH),
        ("MODE_QUERY_NAME", MODE_QUERY_NAME),
        ("CALL_MODE", CALL_MODE),
        ("TABLE_ID_PATTERN", TABLE_ID_PATTERN),
        ("DEFAULT_TABLE_STYLE", DEFAULT_TABLE_STYLE),
    ]:
        assert any(name in line and f'"{path}"' in line for line in rendered.splitlines())


@pytest.mark.parametrize(
    ("name", "tokens"),
    [
        ("SUIT_TOKENS", SuitToken),
        ("RANK_TOKENS", RankToken),
        ("POSITION_TOKENS", PositionToken),
        ("GAME_TOKENS", GameToken),
        ("ANNOUNCEMENT_TOKENS", AnnouncementToken),
        ("STAGE_TOKENS", StageToken),
        ("AWAITING_TOKENS", AwaitingToken),
        ("AUCTION_ACTION_TOKENS", AuctionAction),
        ("LEVEL_TOKENS", Level),
        ("END_REASON_TOKENS", EndReason),
        ("WORD_TOKENS", Word),
        ("RAMSCH_OCCASION_TOKENS", RamschOccasion),
        ("WAITING_CASE_TOKENS", WaitingCase),
        ("OFFER_STATE_TOKENS", OfferState),
        ("CALL_OUTCOME_TOKENS", ControlOutcome),
        ("CALL_REFUSAL_TOKENS", ControlRefusal),
    ],
)
def test_render_lists_every_token_of_the_answer_as_a_const_tuple(name: str, tokens: type[StrEnum]) -> None:
    declaration = generate_wire.render().partition(f"export const {name} = ")[2].partition("as const;")[0]

    assert all(f'"{token.value}"' in declaration for token in tokens)


def test_render_writes_the_start_values_of_a_switched_on_rule_in_the_shape_of_the_answer() -> None:
    declaration = generate_wire.render().partition("export const SWITCH_ON_OPTIONS = ")[2].partition(" as const;")[0]
    as_json = re.sub(r",(\s*[}\]])", r"\1", re.sub(r"^(\s*)(\w+):", r'\1"\2":', declaration, flags=re.MULTILINE))

    assert json.loads(as_json) == options_answer_of(SWITCH_ON_OPTIONS).model_dump(mode="json")


def test_render_names_the_chairs_of_a_table() -> None:
    assert f"export const CHAIRS_PER_TABLE = {CHAIRS_PER_TABLE};" in generate_wire.render()


def test_render_names_the_seconds_after_which_a_seat_is_asked_again() -> None:
    assert f"export const ASK_AGAIN_AFTER = {ASK_AGAIN_AFTER:g};" in generate_wire.render().splitlines()


def test_render_lists_every_valid_bid_in_rising_order() -> None:
    declaration = generate_wire.render().partition("VALID_BIDS = [")[2].partition("]")[0]

    assert [int(number) for number in declaration.replace("\n", " ").replace(",", " ").split()] == list(VALID_BIDS)


def test_render_names_the_card_points_of_a_whole_deck() -> None:
    assert f"export const ALL_POINTS = {ALL_POINTS};" in generate_wire.render().splitlines()


def test_render_names_the_bounds_step_and_default_of_a_series_length() -> None:
    lines = generate_wire.render().splitlines()

    assert f"export const SERIES_LENGTH_MIN = {SERIES_LENGTH_MIN};" in lines
    assert f"export const SERIES_LENGTH_MAX = {SERIES_LENGTH_MAX};" in lines
    assert f"export const SERIES_LENGTH_STEP = {SERIES_LENGTH_STEP};" in lines
    assert f"export const SERIES_LENGTH_DEFAULT = {SERIES_LENGTH_DEFAULT};" in lines


def listed_trumps(game: str) -> list[Card]:
    """The cards the rendered module lists as the trumps of `game`, in the order it lists them."""
    block = generate_wire.render().partition("export const TRUMPS = {")[2].partition("} as const;")[0]
    body = re.search(rf"^    {game}: \[(?:\n(.*?)^    )?\],$", block, flags=re.DOTALL | re.MULTILINE)
    assert body is not None
    suit_of = {token: suit for suit, token in SUIT_TOKENS.items()}
    rank_of = {token: rank for rank, token in RANK_TOKENS.items()}
    return [
        Card(suit_of[suit], rank_of[rank]) for suit, rank in re.findall(r'\["(\w+)", "(\w+)"\]', body.group(1) or "")
    ]


@pytest.mark.parametrize("kind", GameKind, ids=lambda kind: kind.name.lower())
def test_render_lists_the_trumps_of_a_game_highest_first_as_the_engine_plays_them(kind: GameKind) -> None:
    listed = listed_trumps(GAME_TOKENS[kind])

    assert set(listed) == {card for card in DECK if kind.playing_suit(card) is Trump.TRUMP}
    strengths = [kind.strength(card) for card in listed]
    assert strengths == sorted(strengths, reverse=True)


@pytest.mark.parametrize("kind", GameKind, ids=lambda kind: kind.name.lower())
def test_render_lists_the_ranks_outside_the_trumps_of_a_game_highest_first(kind: GameKind) -> None:
    block = generate_wire.render().partition("export const RANKS_OUTSIDE_TRUMP = {")[2].partition("} as const;")[0]
    line = next(line for line in block.splitlines() if line.strip().startswith(f"{GAME_TOKENS[kind]}:"))
    rank_of = {token: rank for rank, token in RANK_TOKENS.items()}
    ranks = [rank_of[token] for token in re.findall(r'"(\w+)"', line)]
    suit = next(suit for suit in Suit if suit is not kind.suit)
    plain = {card.rank for card in DECK if card.suit is suit and kind.playing_suit(card) is suit}
    strengths = [kind.strength(Card(suit, rank)) for rank in ranks]

    assert set(ranks) == plain
    assert strengths == sorted(strengths, reverse=True)


def test_render_names_the_game_a_ramsch_plays_as() -> None:
    assert f'export const RAMSCH_PLAYS_AS = "{GAME_TOKENS[RAMSCH_PLAYS_AS]}";' in generate_wire.render().splitlines()


def test_main_writes_the_module_and_a_following_check_passes(tmp_path: Path) -> None:
    assert generate_wire.main([], root=tmp_path) == 0
    assert (tmp_path / generate_wire.OUTPUT).read_text() == generate_wire.render()
    assert generate_wire.main(["--check"], root=tmp_path) == 0


@pytest.mark.parametrize("stale_content", [None, "// edited by hand\n"])
def test_main_check_fails_for_a_missing_or_edited_module(tmp_path: Path, stale_content: str | None) -> None:
    if stale_content is not None:
        (tmp_path / generate_wire.OUTPUT).parent.mkdir(parents=True)
        (tmp_path / generate_wire.OUTPUT).write_text(stale_content)

    with pytest.raises(SystemExit, match="out of date"):
        generate_wire.main(["--check"], root=tmp_path)


class Colour(StrEnum):
    RED = "red"


class Leaf(BaseModel):
    kind: Literal["leaf"]


class Twig(BaseModel):
    kind: Literal["twig"]


class WithReference(BaseModel):
    leaf: Leaf


class WithNullable(BaseModel):
    note: str | None


class WithArray(BaseModel):
    numbers: list[int]


class WithArrayOfNullables(BaseModel):
    notes: list[str | None]


class WithConstant(BaseModel):
    kind: Literal["leaf"]


class WithEnumConstant(BaseModel):
    colour: Literal[Colour.RED]


class WithNothing(BaseModel):
    nothing: None


class WithUnion(BaseModel):
    branch: Leaf | Twig | None


class TheFirstBranchWithAVeryLongModelName(BaseModel):
    kind: Literal["first"]


class TheSecondBranchWithAVeryLongModelName(BaseModel):
    kind: Literal["second"]


class TheThirdBranchWithAVeryLongModelName(BaseModel):
    kind: Literal["third"]


class WithLongUnion(BaseModel):
    branch: (
        TheFirstBranchWithAVeryLongModelName
        | TheSecondBranchWithAVeryLongModelName
        | TheThirdBranchWithAVeryLongModelName
        | None
    )


class WithDiscriminator(BaseModel):
    branch: Annotated[Leaf | Twig, Field(discriminator="kind")]


class WithEnum(BaseModel):
    colour: Colour


class WithDefault(BaseModel):
    flag: bool = False


class WithNestedDefault(BaseModel):
    inner: WithDefault


class Shade(StrEnum):
    DARK = "dark"


type ColourOrShade = Colour | Shade


class WithAlias(BaseModel):
    tint: ColourOrShade


class TheFirstEnumWithAVeryLongEnumName(StrEnum):
    FIRST = "first"


class TheSecondEnumWithAVeryLongEnumName(StrEnum):
    SECOND = "second"


class TheThirdEnumWithAVeryLongEnumName(StrEnum):
    THIRD = "third"


type LongAlias = (
    TheFirstEnumWithAVeryLongEnumName | TheSecondEnumWithAVeryLongEnumName | TheThirdEnumWithAVeryLongEnumName
)


class WithLongAlias(BaseModel):
    tint: LongAlias


class Plain(RootModel[dict[str, int]]):
    pass


class WithPlainRoot(BaseModel):
    plain: Plain


class WithMapping(BaseModel):
    names: dict[str, int]


class WithTuple(BaseModel):
    pair: tuple[int, str]


@pytest.mark.parametrize(
    ("model", "declaration"),
    [
        pytest.param(WithReference, "export type WithReference = {\n    leaf: Leaf;\n};", id="reference"),
        pytest.param(WithNullable, "    note: string | null;", id="any-of-null"),
        pytest.param(WithArray, "    numbers: number[];", id="array"),
        pytest.param(WithArrayOfNullables, "    notes: (string | null)[];", id="array-of-a-union"),
        pytest.param(WithConstant, '    kind: "leaf";', id="constant"),
        pytest.param(WithEnumConstant, '    colour: "red";', id="constant-from-an-enum-member"),
        pytest.param(WithNothing, "    nothing: null;", id="null-only"),
        pytest.param(WithUnion, "    branch: Leaf | Twig | null;", id="any-of-models"),
        pytest.param(
            WithLongUnion,
            "    branch:\n"
            "        | TheFirstBranchWithAVeryLongModelName\n"
            "        | TheSecondBranchWithAVeryLongModelName\n"
            "        | TheThirdBranchWithAVeryLongModelName\n"
            "        | null;\n",
            id="any-of-too-long-for-a-line-stacks",
        ),
        pytest.param(WithDiscriminator, "    branch: Leaf | Twig;", id="discriminated-union"),
        pytest.param(WithEnum, "    colour: (typeof COLOUR_TOKENS)[number];", id="enum-as-its-token-tuple"),
        pytest.param(WithDefault, "    flag: boolean;", id="field-with-default-is-required"),
        pytest.param(
            WithNestedDefault,
            "export type WithDefault = {\n    flag: boolean;",
            id="nested-field-with-default-is-required",
        ),
    ],
)
def test_answer_types_render_each_construct(model: type[BaseModel], declaration: str) -> None:
    assert declaration in generate_wire.answer_types((model,), {"Colour": "COLOUR_TOKENS"})


def test_answer_types_name_every_model_the_root_reaches() -> None:
    rendered = generate_wire.answer_types((WithDiscriminator,), {})

    assert [line for line in rendered.splitlines() if line.startswith("export type")] == [
        "export type Leaf = {",
        "export type Twig = {",
        "export type WithDiscriminator = {",
    ]


def test_answer_types_fail_for_an_enum_without_a_token_tuple() -> None:
    with pytest.raises(ValueError, match="Colour has no token tuple"):
        generate_wire.answer_types((WithEnum,), {})


@pytest.mark.parametrize(
    "model", [WithMapping, WithTuple, WithPlainRoot], ids=["mapping", "tuple", "model-without-properties-or-union"]
)
def test_answer_types_fail_for_a_construct_they_do_not_render(model: type[BaseModel]) -> None:
    with pytest.raises(ValueError, match="no TypeScript for"):
        generate_wire.answer_types((model,), {})


def test_answer_types_render_a_model_two_roots_reach_once() -> None:
    rendered = generate_wire.answer_types((WithReference, WithDiscriminator), {})

    assert rendered.count("export type Leaf = {") == 1


@pytest.mark.parametrize(
    ("model", "tokens", "declaration"),
    [
        pytest.param(
            WithAlias,
            {"Colour": "COLOUR_TOKENS", "Shade": "SHADE_TOKENS"},
            "export type ColourOrShade = (typeof COLOUR_TOKENS)[number] | (typeof SHADE_TOKENS)[number];",
            id="union-of-enums-the-server-names-is-one-type",
        ),
        pytest.param(
            WithLongAlias,
            {
                "TheFirstEnumWithAVeryLongEnumName": "THE_FIRST_VERY_LONG_TOKENS",
                "TheSecondEnumWithAVeryLongEnumName": "THE_SECOND_VERY_LONG_TOKENS",
                "TheThirdEnumWithAVeryLongEnumName": "THE_THIRD_VERY_LONG_TOKENS",
            },
            "export type LongAlias =\n"
            "    | (typeof THE_FIRST_VERY_LONG_TOKENS)[number]\n"
            "    | (typeof THE_SECOND_VERY_LONG_TOKENS)[number]\n"
            "    | (typeof THE_THIRD_VERY_LONG_TOKENS)[number];\n",
            id="union-alias-too-long-for-a-line-stacks-one-member-per-line",
        ),
    ],
)
def test_answer_types_render_a_union_alias(model: type[BaseModel], tokens: dict[str, str], declaration: str) -> None:
    assert declaration in generate_wire.answer_types((model,), tokens)


def test_answer_types_fail_for_two_models_of_one_name() -> None:
    def named_leaf(module: str) -> type[BaseModel]:
        return type("Leaf", (BaseModel,), {"__module__": module, "__annotations__": {"size": int}})

    class Both(BaseModel):
        first: named_leaf("first.module")
        second: named_leaf("second.module")

    with pytest.raises(ValueError, match=r"two models are named Leaf: first\.module and second\.module"):
        generate_wire.answer_types((Both,), {})
