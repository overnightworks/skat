"""A seated agent's view is the ask: it rests, with an empty state, at every version that waits for nothing from the
agent, and holds only the version, the case, the tools that answer it and the choice at a version that does; the agent
plays a whole hand from its asks and the lines of its window.
"""

import pytest

from skat.engine.deal import Position
from skat.table.hand_state import auction_of, game_of
from skat.web.declaration_tokens import AnnouncementToken
from skat.web.mcp import (
    AGREE_TO_END_SERIES_TOOL,
    AGREE_TO_GIVE_UP_TOOL,
    AUCTION_BID_TOOL,
    AUCTION_HOLD_TOOL,
    AUCTION_PASS_TOOL,
    AUCTION_PLAY_TOOL,
    CONTINUE_AFTER_EVERY_RESULT_TOOL,
    CONTINUE_AFTER_RESULT_TOOL,
    DECLARE_GAME_TOOL,
    DECLINE_GIVE_UP_TOOL,
    PLAY_CARD_TOOL,
    PUT_BACK_CARDS_TOOL,
    RAMSCH_DECLARE_GRAND_HAND_TOOL,
    RAMSCH_PUSH_SKAT_TOOL,
    RAMSCH_PUT_BACK_CARDS_TOOL,
    RAMSCH_TAKE_SKAT_TOOL,
    REFUSE_TO_END_SERIES_TOOL,
    SAY_KONTRA_TOOL,
    SAY_NO_WORD_TOOL,
    START_NEW_SERIES_TOOL,
    STOP_PLAYING_TOOL,
    TAKE_SKAT_TOOL,
)
from tests.support.stored_game import legal_card_of
from tests.web.support import asks
from tests.web.support.agent import agent_account_id, person_steps
from tests.web.support.giving_up import SEAT
from tests.web.support.ramsch_stage import POINTS, AgentRamschTable
from tests.web.support.skat import AgentTable, issuer_skat

FOREHAND, MIDDLEHAND, REARHAND = Position.FOREHAND, Position.MIDDLEHAND, Position.REARHAND

skat = pytest.fixture(name="skat")(issuer_skat)

NOT_WAITING = {"revision": 0, "awaits_you": False, "state": {}}
# Each scene a table asks something in: its id, the case it asks in and the tools that answer it.
GAMES = ["karo", "herz", "pik", "kreuz", "grand", "null"]
SCENES = [
    ("a-bid", asks.a_bid_is_due, "turn", [AUCTION_BID_TOOL, AUCTION_PASS_TOOL]),
    ("a-bid-above-every-value", asks.a_bid_is_due_above_every_value, "turn", [AUCTION_PASS_TOOL]),
    ("the-answer-to-a-bid", asks.a_bid_is_answered, "turn", [AUCTION_HOLD_TOOL, AUCTION_PASS_TOOL]),
    ("the-forehands-game", asks.a_game_is_played_by_the_forehand, "turn", [AUCTION_PLAY_TOOL, AUCTION_PASS_TOOL]),
    ("the-skat-or-a-hand-game", asks.the_skat_is_chosen, "turn", [TAKE_SKAT_TOOL, DECLARE_GAME_TOOL]),
    ("the-two-cards-to-put-back", asks.the_cards_are_put_back, "turn", [PUT_BACK_CARDS_TOOL]),
    ("the-game", asks.the_game_is_declared, "turn", [DECLARE_GAME_TOOL]),
    ("a-card", asks.a_card_is_due, "turn", [PLAY_CARD_TOOL]),
    ("a-give-up-request", asks.a_give_up_is_asked, "give_up", [AGREE_TO_GIVE_UP_TOOL, DECLINE_GIVE_UP_TOOL]),
    ("a-give-up-offer", asks.a_give_up_offer_is_asked, "give_up", [AGREE_TO_GIVE_UP_TOOL, DECLINE_GIVE_UP_TOOL]),
    ("a-shortening-request", asks.a_shortening_is_asked, "give_up", [AGREE_TO_GIVE_UP_TOOL, DECLINE_GIVE_UP_TOOL]),
    ("an-open-play-request", asks.an_open_play_is_asked, "give_up", [AGREE_TO_GIVE_UP_TOOL, DECLINE_GIVE_UP_TOOL]),
    ("a-kontra-word", asks.a_kontra_word_is_open, "kontra", [SAY_KONTRA_TOOL, SAY_NO_WORD_TOOL]),
    (
        "a-kontra-word-before-the-first-card",
        asks.a_kontra_word_is_open_before_the_first_card,
        "kontra",
        [SAY_KONTRA_TOOL, SAY_NO_WORD_TOOL],
    ),
    (
        "the-first-card-waits-for-the-agents-word",
        asks.the_first_card_waits_for_the_agents_word,
        "turn",
        [SAY_KONTRA_TOOL, SAY_NO_WORD_TOOL],
    ),
    ("the-ramsch-stage", asks.the_ramsch_stage_asks, "turn", [RAMSCH_TAKE_SKAT_TOOL, RAMSCH_PUSH_SKAT_TOOL]),
    (
        "the-ramsch-stage-with-the-grand-hand",
        asks.the_ramsch_stage_asks_with_the_grand_hand,
        "turn",
        [RAMSCH_TAKE_SKAT_TOOL, RAMSCH_PUSH_SKAT_TOOL, RAMSCH_DECLARE_GRAND_HAND_TOOL],
    ),
    ("the-ramsch-put-back", asks.the_ramsch_cards_are_put_back, "turn", [RAMSCH_PUT_BACK_CARDS_TOOL]),
    ("a-result", asks.a_result_stands, "result", [CONTINUE_AFTER_RESULT_TOOL]),
    ("the-series-end", asks.the_series_is_over, "series_end", [START_NEW_SERIES_TOOL, STOP_PLAYING_TOOL]),
    (
        "an-end-proposal",
        asks.an_early_end_is_proposed,
        "end_proposal",
        [AGREE_TO_END_SERIES_TOOL, REFUSE_TO_END_SERIES_TOOL],
    ),
]
ASKS = [pytest.param(scene, case, tools, id=name) for name, scene, case, tools in SCENES]
# The request each scene of a request names: the kind, the seat that made it, the level a shortening demands and the
# level a refusal of an offer demands.
REQUESTS = [
    pytest.param(asks.a_give_up_is_asked, {"kind": "give_up", "seat": SEAT[MIDDLEHAND]}, id="a-give-up"),
    pytest.param(
        asks.a_give_up_offer_is_asked,
        {"kind": "give_up_offer", "seat": SEAT[FOREHAND], "refusal_demands": AnnouncementToken.SCHNEIDER},
        id="a-give-up-offer",
    ),
    pytest.param(
        asks.a_shortening_is_asked,
        {"kind": "shortening", "seat": SEAT[MIDDLEHAND], "claim": AnnouncementToken.SCHNEIDER},
        id="a-shortening-to-schneider",
    ),
    pytest.param(asks.an_open_play_is_asked, {"kind": "open_play", "seat": SEAT[FOREHAND]}, id="an-open-play"),
]
# The skill each scene's ask names, where one of its tools is in a group; every other ask names none.
SKILL_NAMED = {
    "a-give-up-request": "skat-endings",
    "a-give-up-offer": "skat-endings",
    "a-shortening-request": "skat-endings",
    "an-open-play-request": "skat-endings",
    "the-ramsch-stage": "skat-ramsch",
    "the-ramsch-stage-with-the-grand-hand": "skat-ramsch",
    "the-ramsch-put-back": "skat-ramsch",
    "the-series-end": "skat-series",
    "an-end-proposal": "skat-series",
}
SKILLS_NAMED = [pytest.param(scene, SKILL_NAMED.get(name), id=name) for name, scene, _, _ in SCENES]
TOOLS_ASKED = [pytest.param(scene, tool, id=f"{name}-{tool}") for name, scene, _, tools in SCENES for tool in tools]


@pytest.fixture
def rearhand_auction(skat, agent):
    """A dealt table where the agent holds the rearhand chair, which the first acts of the auction pass by."""
    table = AgentTable(skat, agent, REARHAND)
    skat.client.cookies.clear()
    return table


class TestTheViewRestsWhileTheTableWaitsForNothingFromTheAgent:
    def test_it_reads_revision_0_with_an_empty_state_and_no_trace_and_stays_so_after_another_seats_act(
        self, agent, rearhand_auction
    ):
        table = rearhand_auction
        version = table.record.version

        before = agent.view(table.table_id)
        table.middlehand_bids()
        person_steps(table, FOREHAND, "/auction/hold")
        after = agent.view(table.table_id)

        assert table.record.version == version + 2
        assert before == after == NOT_WAITING

    def test_a_leader_who_declined_its_word_rests_while_the_first_card_waits_for_another_seats_word(self, skat, agent):
        table = asks.the_first_card_waits_for_another_seats_word(skat, agent)

        assert agent.view(table.table_id) == NOT_WAITING

    def test_read_table_still_answers_the_whole_table_for_the_same_seat(self, agent, rearhand_auction):
        answer = agent.read(rearhand_auction.table_id).json()

        assert len(answer["hand"]["own_cards"]) == 10
        assert [chair.get("is_mine", False) for chair in answer["chairs"]].count(True) == 1
        assert "options" not in answer


DECLARING_CHOICES = [
    pytest.param(
        asks.the_skat_is_chosen,
        {
            "hand": True,
            "announcements": ["none", "schneider", "schwarz"],
            "announcement_games": [game for game in GAMES if game != "null"],
            "ouvert_games": GAMES,
        },
        id="before-taking-the-skat",
    ),
    pytest.param(
        asks.the_game_is_declared,
        {"hand": False, "announcements": ["none"], "announcement_games": [], "ouvert_games": ["null"]},
        id="after-putting-it-back",
    ),
]


class TestTheDeclaringAskCarriesTheChoiceSet:
    @pytest.mark.parametrize(("scene", "choice"), DECLARING_CHOICES)
    def test_it_names_what_declare_game_accepts_there_and_declares_it(self, skat, agent, scene, choice):
        table = scene(skat, agent)
        ask = agent.view(table.table_id)["state"]

        declared = agent.call(
            DECLARE_GAME_TOOL,
            table_id=table.table_id,
            command_id=asks.fresh_command_id(),
            version=ask["version"],
            game="null",
            hand=ask["declaring"]["hand"],
            ouvert=True,
            announcement=ask["declaring"]["announcements"][0],
        )

        assert ask["declaring"] == choice
        assert declared.is_error is False

    def test_the_putting_back_ask_carries_no_choice_set(self, skat, agent):
        table = asks.the_cards_are_put_back(skat, agent)

        assert "declaring" not in agent.view(table.table_id)["state"]


class TestTheStateIsTheAsk:
    @pytest.mark.parametrize(("scene", "case", "tools"), ASKS)
    def test_it_holds_the_version_the_case_and_the_tools_and_no_chairs_or_options(
        self, skat, agent, scene, case, tools
    ):
        table = scene(skat, agent)

        view = agent.view(table.table_id)

        assert view["awaits_you"] is True
        assert (view["state"]["version"], view["state"]["case"], view["state"]["tools"]) == (
            table.record.version,
            case,
            tools,
        )
        assert {"chairs", "hand", "options"}.isdisjoint(view["state"])

    @pytest.mark.parametrize(("scene", "skill"), SKILLS_NAMED)
    def test_it_names_the_skill_of_a_tool_it_names_and_no_skill_otherwise(self, skat, agent, scene, skill):
        table = scene(skat, agent)

        assert agent.view(table.table_id)["state"].get("skills") == (None if skill is None else [skill])

    def test_a_bid_that_no_value_can_raise_names_no_next_bid(self, skat, agent):
        table = asks.a_bid_is_due_above_every_value(skat, agent)

        assert "next_bid" not in agent.view(table.table_id)["state"]

    @pytest.mark.parametrize(("scene", "tool"), TOOLS_ASKED)
    def test_every_tool_the_ask_names_is_accepted_with_the_asks_version_and_choice(self, skat, agent, scene, tool):
        table = scene(skat, agent)

        answered = asks.answers(agent, table.table_id, agent.view(table.table_id), tool)

        assert answered.is_error is False, answered.text

    @pytest.mark.parametrize(("scene", "request_asked"), REQUESTS)
    def test_a_request_names_its_kind_the_seat_that_made_it_and_the_level_a_shortening_demands(
        self, skat, agent, scene, request_asked
    ):
        table = scene(skat, agent)

        assert agent.view(table.table_id)["state"]["request"] == request_asked


class TestTheOpenCardsOfOtherSeats:
    """An open game's cards are told by no line, so the ask of an opponent holds them."""

    def test_an_opponents_ask_holds_the_declarers_open_cards(self, agent, forehand_auction):
        table = forehand_auction
        table.declared_grand_ouvert()

        ask = agent.view(table.table_id)["state"]

        assert [(each["seat"], len(each["cards"])) for each in ask["open_cards"]] == [(1, 10)]

    def test_the_declarers_own_ask_holds_no_open_cards(self, agent, middlehand_auction):
        table = middlehand_auction
        table.declared_grand_ouvert()
        table.accepted(next(each for each in table.record.hand.hands[FOREHAND]))

        ask = agent.view(table.table_id)["state"]

        assert (ask["case"], "open_cards" in ask) == ("turn", False)


def cards_told_by(lines):
    """The cards the agent holds by what its lines tell: the deal, the skat taken and put back, the cards played."""
    held = set()
    for line in lines:
        text = line["text"]
        if line["kind"] == "deal":
            held = set(text.split(" and hold ")[1].split(", "))
        elif line["own"] and text.startswith("takes the skat: "):
            held |= set(text.removeprefix("takes the skat: ").split(", "))
        elif line["own"] and text.startswith("puts two cards back: "):
            held -= set(text.removeprefix("puts two cards back: ").split(", "))
        elif line["own"] and text.startswith("plays "):
            held.discard(text.removeprefix("plays ").split(" and seat ")[0])
    return held


def cards_named(cards):
    return {f"{each['suit']} {each['rank']}" for each in cards}


def a_ramsch_is_played_by_every_pass(skat, agent):
    return AgentRamschTable(skat, agent, {"ramsch": POINTS})


def the_grand_hand_is_declared_out_of_a_ramsch_deal(skat, agent):
    table = asks.the_ramsch_stage_asks_with_the_grand_hand(skat, agent)
    declared = asks.answers(agent, table.table_id, agent.view(table.table_id), RAMSCH_DECLARE_GRAND_HAND_TOOL)
    assert declared.is_error is False
    return table


# Each hand the agent plays from its asks: how its table starts, the tools it prefers where it has a choice, what it
# declares, and the game the table's answer shows in every card ask.
HANDS = [
    pytest.param(asks.a_bid_is_due, (), {}, "herz", id="a-declared-game"),
    pytest.param(asks.a_bid_is_due, (), {"game": "null"}, "null", id="a-null"),
    pytest.param(a_ramsch_is_played_by_every_pass, (AUCTION_PASS_TOOL,), {}, "ramsch", id="a-ramsch"),
    pytest.param(
        the_grand_hand_is_declared_out_of_a_ramsch_deal, (), {}, "grand", id="a-grand-hand-out-of-a-ramsch-deal"
    ),
]


def is_the_table_answers_hand_and_game(table, position, ask):
    """The ask's hand and game are the table answer's at the same version, read from the page's route."""
    page = table.read_as(table.at[position]).json()
    hand = page["hand"]
    declaring = hand["declaring"]
    game = {"ramsch": True} if hand["ramsch"] else {key: declaring[key] for key in ("declarer_seat", "declaration")}
    return (ask["version"], ask["own_cards"], ask["game"]) == (page["version"], hand["own_cards"], game)


def the_game_told_in(ask):
    return "ramsch" if "ramsch" in ask["game"] else ask["game"]["declaration"]["game"]


class TestAnAgentPlaysAWholeHandFromItsAsksAndLines:
    @pytest.mark.parametrize(("scene", "prefers", "declares", "game"), HANDS)
    def test_it_plays_every_card_from_its_asks_and_lines_and_each_card_ask_holds_the_hand_and_the_game_of_the_table(
        self, skat, agent, scene, prefers, declares, game
    ):
        table = scene(skat, agent)
        told_in, cards_played = set(), 0

        while True:
            view = agent.view(table.table_id)
            if not view["awaits_you"]:
                other_seat_acts(table)
                continue
            ask = view["state"]
            if ask["case"] == "result":
                break
            held = cards_told_by(agent.window(table.table_id)["entries"])
            if PUT_BACK_CARDS_TOOL in ask["tools"]:
                assert held == cards_named(ask["put_back_cards"])
            if PLAY_CARD_TOOL in ask["tools"]:
                assert cards_named(ask["legal_cards"]) <= held == cards_named(ask["own_cards"])
                assert is_the_table_answers_hand_and_game(table, MIDDLEHAND, ask)
                told_in.add(the_game_told_in(ask))
                cards_played += 1
            else:
                assert {"own_cards", "game"}.isdisjoint(ask)
            tool = next((each for each in ask["tools"] if each in prefers), ask["tools"][0])
            chosen = declares if tool == DECLARE_GAME_TOOL else {}
            assert asks.answers(agent, table.table_id, view, tool, **chosen).is_error is False

        assert (told_in, cards_played > 0) == ({game}, True)

    @pytest.mark.parametrize(
        ("scene", "position"),
        [
            pytest.param(
                asks.the_first_card_waits_for_the_agents_word, FOREHAND, id="the-first-card-waits-for-his-word"
            ),
            pytest.param(asks.a_card_is_due, MIDDLEHAND, id="a-card"),
        ],
    )
    def test_each_ask_of_a_card_turn_holds_the_hand_and_the_game_of_the_table(self, skat, agent, scene, position):
        table = scene(skat, agent)

        ask = agent.view(table.table_id)["state"]

        assert ask["case"] == "turn"
        assert is_the_table_answers_hand_and_game(table, position, ask)

    def test_an_opponents_card_ask_names_the_declarer_as_the_table_answer_does(self, agent, forehand_auction):
        table = forehand_auction
        table.declared_grand_ouvert()

        ask = agent.view(table.table_id)["state"]

        assert is_the_table_answers_hand_and_game(table, FOREHAND, ask)


def says_continue_after_every_result(agent, table):
    answered = agent.call(CONTINUE_AFTER_EVERY_RESULT_TOOL, table_id=table.table_id, command_id=asks.fresh_command_id())
    assert answered.is_error is False, answered.text
    return answered.json()


def plays_the_hand_out(agent, table):
    """The agent answers each ask with the first tool it names, the people pass or play, until the hand has ended."""
    while table.record.hand is not None:
        view = agent.view(table.table_id)
        if view["awaits_you"]:
            assert asks.answers(agent, table.table_id, view).is_error is False
        else:
            other_seat_acts(table)


class TestTheWordToContinueAfterEveryResult:
    def test_the_ask_names_the_word_from_the_moment_it_is_said_and_not_before(self, agent, middlehand_auction):
        table = middlehand_auction
        before = agent.view(table.table_id)["state"]

        told = says_continue_after_every_result(agent, table)

        assert "continues" not in before
        assert told["ask"]["continues"] is True
        assert agent.view(table.table_id)["state"]["continues"] is True

    @pytest.mark.parametrize(
        ("scene", "case"),
        [
            pytest.param(asks.the_series_is_over, "series_end", id="a-series-end"),
            pytest.param(asks.an_early_end_is_proposed, "end_proposal", id="an-end-proposal"),
        ],
    )
    def test_a_series_end_and_an_end_proposal_still_wait_for_the_agent(self, skat, agent, scene, case):
        table = scene(skat, agent)

        says_continue_after_every_result(agent, table)

        view = agent.view(table.table_id)
        assert (view["awaits_you"], view["state"]["case"], view["state"]["continues"]) == (True, case, True)

    @pytest.mark.parametrize(
        ("with_the_word", "awaits_you", "case"),
        [
            pytest.param(False, True, "result", id="without-the-word-the-view-waits-at-the-result"),
            pytest.param(True, False, None, id="with-the-word-the-chair-is-ready-and-the-view-rests"),
        ],
    )
    def test_the_view_waits_at_a_result_only_without_the_word(
        self, skat, agent, middlehand_auction, with_the_word, awaits_you, case
    ):
        table = middlehand_auction
        if with_the_word:
            says_continue_after_every_result(agent, table)

        plays_the_hand_out(agent, table)

        view = agent.view(table.table_id)
        chairs = {chair.occupant.account_id: chair.ready for chair in table.record.chairs}
        assert view["awaits_you"] is awaits_you
        assert view["state"].get("case") == case
        assert chairs.pop(agent_account_id(skat)) is with_the_word
        assert not any(chairs.values())


def other_seat_acts(table):
    """The person on turn passes in the auction or plays the first card its game accepts."""
    if game_of(table.record) is None:
        position = auction_of(table.record).actor
        table.passes(position)
        return
    position, played = legal_card_of(table.record)
    assert table.send(table.at[position], played).status_code == 200
