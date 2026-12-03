from typing import TYPE_CHECKING, Any

import pytest
from playwright.sync_api import expect

from skat.engine.cards import Card, Rank, Suit
from skat.engine.games import GameKind
from skat.engine.play import legal_cards, trick_winner
from skat.web.playing import TABLE_CARD_SUFFIX, TABLE_GIVE_UP_SUFFIX
from skat.web.table_tokens import RANK_TOKENS, SUIT_TOKENS
from skat.web.words import SOURCE_LANGUAGE, text
from tests.e2e.support.declaring import hand_key, reload_and_wait
from tests.e2e.support.hands import faces_of, open_cards, open_hands, own_cards
from tests.e2e.support.ouvert import (
    OPEN_TAG,
    declarer_chair,
    expect_the_game_named,
    onlookers,
    open_tag,
    tap_keys,
    the_view,
)
from tests.e2e.support.people import WIDTHS
from tests.e2e.support.result_card import CARD as RESULT_CARD
from tests.e2e.support.server import AlwaysTheSameDeal

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from tests.e2e.support.declaring import DeclaringTable

CARDS_IN_A_HAND = 10
WINNING_DEAL_SEED = 1
GRAND = text(SOURCE_LANGUAGE, "game.grand")
GRAND_OUVERT = text(SOURCE_LANGUAGE, "game.ouvertName", game=GRAND)
TOKEN_SUITS: dict[str, Suit] = {token: suit for suit, token in SUIT_TOKENS.items()}
TOKEN_RANKS: dict[str, Rank] = {token: rank for rank, token in RANK_TOKENS.items()}
NULL_GAME = text(SOURCE_LANGUAGE, "game.null")
NULL_OUVERT = text(SOURCE_LANGUAGE, "game.ouvertName", game=NULL_GAME)
NULL_OUVERT_HAND = text(SOURCE_LANGUAGE, "game.ouvertHandName", game=NULL_GAME)
SCHNEIDER = text(SOURCE_LANGUAGE, "declare.levelSchneider")
ANNOUNCE = text(SOURCE_LANGUAGE, "declare.announceGame")
NULL_OUVERT_VALUE = 46
NULL_OUVERT_HAND_VALUE = 59


def declare_grand_ouvert(table: DeclaringTable) -> None:
    table.declare_through_the_api(action="declare", game="grand", hand=True, ouvert=True, announcement="schwarz")


def engine_card(card: dict[str, str]) -> Card:
    return Card(TOKEN_SUITS[card["suit"]], TOKEN_RANKS[card["rank"]])


def play(table: DeclaringTable, seat: int, card: Card) -> None:
    table.step(seat, TABLE_CARD_SUFFIX, suit=SUIT_TOKENS[card.suit], rank=RANK_TOKENS[card.rank])


def seat_of_position(table: DeclaringTable, position: str) -> int:
    chairs = the_view(table, table.declarer_seat)["chairs"]
    return next(chair["seat"] for chair in chairs if chair["hand"]["position"] == position)


# Every hand is dealt as one in which the declarer can win a first trick of Grand.
pytestmark = [pytest.mark.e2e, pytest.mark.skat_server(random_source=AlwaysTheSameDeal(WINNING_DEAL_SEED))]


def declarer_cards_while_the_declarer_wins_the_first_trick(table: DeclaringTable) -> Iterator[Card]:
    """Plays until the declarer has led his second card, yielding each card of his after it is played.

    The three hands are known by API, so the first trick is played to a triple the declarer wins: an opponent's
    trick would end the game announced Schwarz at once, and the second card would never be played."""
    forehand, rearhand = seat_of_position(table, "forehand"), seat_of_position(table, "rearhand")
    held = {
        seat: tuple(engine_card(card) for card in the_view(table, seat)["hand"]["own_cards"])
        for seat in (forehand, table.declarer_seat, rearhand)
    }
    kind = GameKind.GRAND
    for lead in held[forehand]:
        for answer in legal_cards(held[table.declarer_seat], lead, kind):
            for last in legal_cards(held[rearhand], lead, kind):
                if trick_winner((lead, answer, last), kind) == 1:
                    play(table, forehand, lead)
                    play(table, table.declarer_seat, answer)
                    yield answer
                    play(table, rearhand, last)
                    second = next(card for card in held[table.declarer_seat] if card != answer)
                    play(table, table.declarer_seat, second)
                    yield second
                    return
    message = "no first trick the declarer wins"
    raise AssertionError(message)


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_everyone_but_the_declarer_sees_the_open_cards_from_the_declaration_on(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declare_grand_ouvert(table)
    held = {(card["suit"], card["rank"]) for card in the_view(table, table.declarer_seat)["hand"]["own_cards"]}

    for person in onlookers(table):
        chair = declarer_chair(person, table)
        expect(open_cards(chair)).to_have_count(CARDS_IN_A_HAND)
        assert faces_of(open_cards(chair)) == held
        expect(open_tag(person)).to_have_count(0)
        expect_the_game_named(person, GRAND_OUVERT)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_declarer_keeps_the_own_hand_and_wears_the_tag_instead_of_open_rows(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declare_grand_ouvert(table)

    expect(own_cards(table.declarer)).to_have_count(CARDS_IN_A_HAND)
    expect(open_tag(table.declarer)).to_contain_text(OPEN_TAG)
    expect(open_hands(table.declarer)).to_have_count(0)
    expect_the_game_named(table.declarer, GRAND_OUVERT)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_the_open_rows_lose_each_card_the_declarer_plays_and_survive_a_reload(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declare_grand_ouvert(table)

    played: set[tuple[str, str]] = set()
    for card in declarer_cards_while_the_declarer_wins_the_first_trick(table):
        played.add((SUIT_TOKENS[card.suit], RANK_TOKENS[card.rank]))
        for person in onlookers(table):
            chair = declarer_chair(person, table)
            expect(open_cards(chair)).to_have_count(CARDS_IN_A_HAND - len(played))
            assert not faces_of(open_cards(chair)) & played

    for person in onlookers(table):
        reload_and_wait(person)
        chair = declarer_chair(person, table)
        expect(open_cards(chair)).to_have_count(CARDS_IN_A_HAND - len(played))
        assert not faces_of(open_cards(chair)) & played
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_game_that_is_not_ouvert_shows_nobody_open_cards_and_no_tag(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    table.declare_through_the_api(action="declare", game="grand", hand=True, ouvert=False, announcement="none")

    for person in (*onlookers(table), table.declarer):
        expect_the_game_named(person, text(SOURCE_LANGUAGE, "game.handName", game=GRAND))
        expect(open_hands(person)).to_have_count(0)
        expect(open_tag(person)).to_have_count(0)
    assert page_errors == []


def give_up_and_read_the_result(table: DeclaringTable, label: str, value: int) -> None:
    table.step(table.declarer_seat, TABLE_GIVE_UP_SUFFIX)
    for person in (table.declarer, *onlookers(table)):
        expect(person.locator(RESULT_CARD)).to_contain_text(label)
        expect(open_hands(person)).to_have_count(0)
    assert the_view(table, table.declarer_seat)["result"]["game_value"] == value


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_given_up_null_ouvert_game_is_valued_and_named_on_every_result_card(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    table.put_the_skat_back()
    table.declare_through_the_api(action="declare", game="null", hand=False, ouvert=True, announcement="none")

    give_up_and_read_the_result(table, NULL_OUVERT, NULL_OUVERT_VALUE)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_given_up_null_ouvert_hand_game_is_valued_and_named_on_every_result_card(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    table.declare_through_the_api(action="declare", game="null", hand=True, ouvert=True, announcement="none")

    give_up_and_read_the_result(table, NULL_OUVERT_HAND, NULL_OUVERT_HAND_VALUE)
    assert page_errors == []


@pytest.mark.parametrize("form_factor", WIDTHS)
def test_a_game_without_ouvert_is_stored_with_ouvert_false_and_plaque_as_before(
    deal_a_declaring_table: Callable[..., DeclaringTable], page_errors: list[str], form_factor: dict[str, Any]
) -> None:
    table = deal_a_declaring_table(form_factor)
    declarer = table.declarer
    hand_key(declarer).click()
    tap_keys(declarer, text(SOURCE_LANGUAGE, "game.herz"), SCHNEIDER, ANNOUNCE)
    expect(
        declarer.get_by_text(text(SOURCE_LANGUAGE, "game.handName", game=text(SOURCE_LANGUAGE, "game.herz")))
    ).to_be_visible()
    expect(declarer.get_by_text(text(SOURCE_LANGUAGE, "game.announcedSchneider"), exact=True)).to_be_visible()
    declaration = table.declaring_as_the_declarer_sees_it()["declaration"]
    assert declaration == {"game": "herz", "hand": True, "ouvert": False, "announcement": "schneider"}
    for person in onlookers(table):
        expect(open_hands(person)).to_have_count(0)
    assert page_errors == []
