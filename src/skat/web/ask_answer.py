"""What a seated agent's view holds while the table waits for it: the ask, and nothing of the table.

The ask is the version every named tool takes, the case the table waits in, the tools that answer it and the choice
those tools pick from: the legal cards, the cards to put back, the next bid, the word, the request or the series and
result the next hand follows. It adds the plan the agent holds for a running auction, the member that nudged it and the
open cards of the other seats, which no line of the window tells; a card ask also holds the agent's whole remaining
hand and the game in force. The chairs, the options and the rules are told by the window's lines and `read_table`.

An agent's act answer and refusal carry the same ask under `ask`, as the view holds it after the act, and an act that
reveals something to the agent adds it: the skat a take shows and, while the hand runs on, the seat that took the
trick a card completed.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final, Literal

from pydantic import BaseModel

from skat.engine.bidding import Awaiting
from skat.engine.declaration import Announcement, Stage, declaring_choices
from skat.engine.games import GameKind
from skat.engine.kontra import Word  # noqa: TC001 - pydantic reads the field type at runtime
from skat.engine.narrowing import present
from skat.engine.schieberamsch import GrandHandRule
from skat.table.acts import ActKind, Played
from skat.table.awaiting import WaitingCase, waiting_case
from skat.table.nudging import nudge_states
from skat.web.declaration_tokens import ANNOUNCEMENT_TOKENS, GAME_TOKENS, AnnouncementToken, GameToken
from skat.web.mcp import (
    AGREE_TO_END_SERIES_TOOL,
    AGREE_TO_GIVE_UP_TOOL,
    AUCTION_BID_TOOL,
    AUCTION_HOLD_TOOL,
    AUCTION_PASS_TOOL,
    AUCTION_PLAY_TOOL,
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
    skills_naming,
)
from skat.web.tables import (
    AuctionPlanAnswer,
    CardAnswer,
    DeclarationAnswer,
    OpenHandAnswer,
    auction_plan_answer_of,
    card_answer_of,
    declaration_answer_of,
    nudge_answer_of,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from skat.engine.cards import Card
    from skat.table.acts import Act
    from skat.table.auction import AuctionView
    from skat.table.declaring import DeclaringView
    from skat.table.member_view import MemberActs
    from skat.table.playing import PlayingView
    from skat.table.pushing import PushingView
    from skat.table.views import HandView, TableView


class RequestKind(StrEnum):
    """What another seat asks of the agent: the value is the name clients read."""

    GIVE_UP = "give_up"
    GIVE_UP_OFFER = "give_up_offer"
    SHORTENING = "shortening"
    OPEN_PLAY = "open_play"
    END_SERIES = "end_series"


class RequestAnswer(BaseModel):
    """A request the agent answers: the seat that made it, for a shortening the level it demands, and for an offer, the
    give-up only the declarer answers, `refusal_demands`, the level that declining it demands from now on.
    """

    kind: RequestKind
    seat: int
    claim: AnnouncementToken | None = None
    refusal_demands: AnnouncementToken | None = None


class DeclaringChoiceAnswer(BaseModel):
    """What `declare_game` accepts now: `hand` the value it must take, `announcements` the ones it may name, only for
    the `announcement_games` (any other game takes `none`), and `ouvert_games` the games it may be open in.
    """

    hand: bool
    announcements: list[AnnouncementToken]
    announcement_games: list[GameToken]
    ouvert_games: list[GameToken]


class DeclaredGameAnswer(BaseModel):
    """The game in force once a declarer declared it: the declarer's seat and the declaration the table answer shows."""

    declarer_seat: int
    declaration: DeclarationAnswer


class RamschGameAnswer(BaseModel):
    """The game in force while a Ramsch is played; it has no declarer and no declaration."""

    ramsch: Literal[True]


class AskAnswer(BaseModel):
    """What the table asks of the agent now, only the fields its case fills. `tools` are the tools that answer it, each
    taking `version` where it takes one; `legal_cards` and `put_back_cards` are the cards a card or a put-back picks
    from, `own_cards` and `game` the agent's whole remaining hand and the game in force at a card ask, `next_bid` the
    lowest bid, `standing_bid` the bid a hold keeps up, `word` the Kontra word the agent may say, `request` what
    another seat asks, `series`, `ordinal` and `settings` what „Weiter“ and „Neue Serie“ name; `plan` is the agent's own
    plan for the running auction, `nudger` the member that nudged it, `open_cards` the cards another seat has opened,
    `declaring` what `declare_game` accepts.
    `continues` is true while the agent's chair holds its standing word to continue after each result, which the ask of
    the moment does not repeat. `skills` are the skills whose tools include one of `tools`, which the agent loads
    before it calls that tool.
    """

    version: int
    case: WaitingCase
    tools: list[str]
    legal_cards: list[CardAnswer] | None = None
    put_back_cards: list[CardAnswer] | None = None
    own_cards: list[CardAnswer] | None = None
    game: DeclaredGameAnswer | RamschGameAnswer | None = None
    next_bid: int | None = None
    standing_bid: int | None = None
    word: Word | None = None
    request: RequestAnswer | None = None
    series: int | None = None
    ordinal: int | None = None
    settings: int | None = None
    plan: AuctionPlanAnswer | None = None
    nudger: str | None = None
    open_cards: list[OpenHandAnswer] | None = None
    declaring: DeclaringChoiceAnswer | None = None
    continues: bool = False
    skills: list[str] = []


class AfterActAnswer(BaseModel):
    """What an act's answer adds to what was done: `skat` the cards a take showed the agent, `trick_taker` the seat
    that took the trick the agent's card completed, `ask` what the table asks of the agent now, none while it waits for
    someone else.
    """

    skat: list[CardAnswer] | None = None
    trick_taker: int | None = None
    ask: AskAnswer | None = None


ACT_KIND_OF_TOOL: Final = {
    TAKE_SKAT_TOOL: ActKind.TAKE_SKAT,
    RAMSCH_TAKE_SKAT_TOOL: ActKind.TAKE_SKAT,
    PLAY_CARD_TOOL: ActKind.PLAY,
}
"""The tools whose act tells the agent something the view does not: the kind of the act it adds."""

_DECLARING_TOOLS: Final = {
    Stage.CHOOSING: [TAKE_SKAT_TOOL, DECLARE_GAME_TOOL],
    Stage.DISCARDING: [PUT_BACK_CARDS_TOOL],
    Stage.PICKED: [DECLARE_GAME_TOOL],
    Stage.DECLARED: [],
}
_WORD_TOOLS: Final = [SAY_KONTRA_TOOL, SAY_NO_WORD_TOOL]


def _cards(cards: Iterable[Card]) -> list[CardAnswer]:
    return [card_answer_of(card) for card in cards]


def _last_own_act(acts: MemberActs, kind: ActKind) -> Act | None:
    return next((act for act in reversed(acts.acts) if act.seat == acts.own_seat and act.kind is kind), None)


def after_act_answer(tool: str, acts: MemberActs | None, ask: AskAnswer | None) -> AfterActAnswer:
    """The answer after `tool`'s act: the ask, and what the agent's last act of the kind the tool adds tells it; `acts`
    are the window's acts, read for a tool of `ACT_KIND_OF_TOOL` only.
    """
    kind = ACT_KIND_OF_TOOL.get(tool)
    act = None if kind is None or acts is None else _last_own_act(acts, kind)
    match None if act is None else act.detail:
        case tuple() as cards:
            return AfterActAnswer(skat=_cards(cards), ask=ask)
        case Played(trick_taker=int() as taker):
            return AfterActAnswer(trick_taker=taker, ask=ask)
        case _:
            return AfterActAnswer(ask=ask)


@dataclass(frozen=True)
class _Asking:
    """What every ask of the viewer shares: the view it is read from, the case and the viewer's own seat."""

    view: TableView
    case: WaitingCase
    own_seat: int

    def ask(
        self,
        tools: list[str],
        *,
        legal_cards: list[CardAnswer] | None = None,
        put_back_cards: list[CardAnswer] | None = None,
        own_cards: list[CardAnswer] | None = None,
        game: DeclaredGameAnswer | RamschGameAnswer | None = None,
        next_bid: int | None = None,
        standing_bid: int | None = None,
        word: Word | None = None,
        request: RequestAnswer | None = None,
        series: int | None = None,
        ordinal: int | None = None,
        settings: int | None = None,
        declaring: DeclaringChoiceAnswer | None = None,
    ) -> AskAnswer:
        return AskAnswer(
            version=self.view.version,
            case=self.case,
            tools=tools,
            legal_cards=legal_cards,
            put_back_cards=put_back_cards,
            own_cards=own_cards,
            game=game,
            next_bid=next_bid,
            standing_bid=standing_bid,
            word=word,
            request=request,
            series=series,
            ordinal=ordinal,
            settings=settings,
            plan=self._plan(),
            nudger=self._nudger(),
            open_cards=self._open_cards(),
            declaring=declaring,
            continues=self._continues(),
            skills=skills_naming(tools),
        )

    def _continues(self) -> bool:
        return next(chair.continues for chair in self.view.chairs if chair.seat == self.own_seat)

    def _plan(self) -> AuctionPlanAnswer | None:
        """The agent's own plan, while the auction it is for runs."""
        hand = self.view.hand
        return None if hand is None or hand.auction.awaiting is None else auction_plan_answer_of(hand.auction.plan)

    def _nudger(self) -> str | None:
        shown = nudge_answer_of(self.view, nudge_states(self.view).get(self.own_seat))
        return None if shown is None else shown.by_name

    def _open_cards(self) -> list[OpenHandAnswer] | None:
        """The cards the other seats have opened, which no line tells."""
        hand = self.view.hand
        if hand is None:
            return None
        opened = [] if hand.playing is None else [(each.seat, each.cards) for each in hand.playing.open_hands]
        declaring = hand.declaring
        if declaring is not None and declaring.open_cards:
            opened.append((declaring.declarer_seat, declaring.open_cards))
        shown = [OpenHandAnswer(seat=seat, cards=_cards(cards)) for seat, cards in opened if seat != self.own_seat]
        return shown or None


def _auction_ask(asking: _Asking, auction: AuctionView) -> AskAnswer:
    match auction.awaiting:
        case Awaiting.BID:
            if not auction.values:
                return asking.ask([AUCTION_PASS_TOOL])
            return asking.ask([AUCTION_BID_TOOL, AUCTION_PASS_TOOL], next_bid=auction.values[0])
        case Awaiting.ANSWER:
            return asking.ask([AUCTION_HOLD_TOOL, AUCTION_PASS_TOOL], standing_bid=auction.standing)
        case _:
            return asking.ask([AUCTION_PLAY_TOOL, AUCTION_PASS_TOOL])


def _declaring_choice(stage: Stage) -> DeclaringChoiceAnswer | None:
    choices = declaring_choices(stage)
    if choices is None:
        return None
    return DeclaringChoiceAnswer(
        hand=choices.hand,
        announcements=[ANNOUNCEMENT_TOKENS[each] for each in Announcement if each in choices.announcements],
        announcement_games=[GAME_TOKENS[each] for each in GameKind if each in choices.announcement_games],
        ouvert_games=[GAME_TOKENS[each] for each in GameKind if each in choices.ouvert_games],
    )


def _declaring_ask(asking: _Asking, hand: HandView, declaring: DeclaringView) -> AskAnswer:
    put_back = _cards(hand.own_cards) if declaring.stage is Stage.DISCARDING else None
    return asking.ask(
        _DECLARING_TOOLS[declaring.stage], put_back_cards=put_back, declaring=_declaring_choice(declaring.stage)
    )


def _pushing_ask(asking: _Asking, pushing: PushingView) -> AskAnswer:
    if pushing.stage is Stage.DISCARDING:
        return asking.ask([RAMSCH_PUT_BACK_CARDS_TOOL], put_back_cards=_cards(pushing.put_back_cards))
    tools = [RAMSCH_TAKE_SKAT_TOOL, RAMSCH_PUSH_SKAT_TOOL]
    ramsch = asking.view.options.ramsch if asking.view.options is not None else None
    if ramsch is not None and ramsch.grand_hand is GrandHandRule.ALLOWED:
        tools.append(RAMSCH_DECLARE_GRAND_HAND_TOOL)
    return asking.ask(tools)


def _game_in_force(hand: HandView) -> DeclaredGameAnswer | RamschGameAnswer:
    """The game the hand is played in: a Ramsch, or the declarer's declaration (a Grand Hand declared out of a Ramsch
    deal is one).
    """
    if hand.ramsch:
        return RamschGameAnswer(ramsch=True)
    declaring = present(hand.declaring)
    return DeclaredGameAnswer(
        declarer_seat=declaring.declarer_seat, declaration=declaration_answer_of(present(declaring.declaration))
    )


def _card_ask(asking: _Asking, hand: HandView, playing: PlayingView) -> AskAnswer:
    """The card, with the word the agent may still say, the agent's whole hand and the game; while the first card waits
    for words the word alone answers.
    """
    kontra = playing.kontra
    word = None if kontra is None or kontra.my_word_answered else kontra.my_word
    words = [] if word is None else _WORD_TOOLS
    own_cards, game = _cards(hand.own_cards), _game_in_force(hand)
    if kontra is not None and kontra.first_card_waits_on:
        return asking.ask(words, word=word, own_cards=own_cards, game=game)
    return asking.ask(
        [PLAY_CARD_TOOL, *words],
        legal_cards=_cards(playing.legal_cards),
        word=word,
        own_cards=own_cards,
        game=game,
    )


def _turn_ask(asking: _Asking, hand: HandView) -> AskAnswer:
    if hand.playing is not None:
        return _card_ask(asking, hand, hand.playing)
    if hand.declaring is not None:
        return _declaring_ask(asking, hand, hand.declaring)
    if hand.pushing is not None:
        return _pushing_ask(asking, hand.pushing)
    return _auction_ask(asking, hand.auction)


def _request_of(playing: PlayingView) -> RequestAnswer:
    """The give-up, its offer, shortening or open play of the running game that waits for the agent's answer."""
    if playing.open_play_seat is not None:
        return RequestAnswer(kind=RequestKind.OPEN_PLAY, seat=playing.open_play_seat)
    if playing.shortening is not None:
        claim = ANNOUNCEMENT_TOKENS[playing.shortening.claim]
        return RequestAnswer(kind=RequestKind.SHORTENING, seat=playing.shortening.asking_seat, claim=claim)
    give_up = present(playing.give_up)
    if give_up.refusal_demands is not None:
        demands = ANNOUNCEMENT_TOKENS[give_up.refusal_demands]
        return RequestAnswer(kind=RequestKind.GIVE_UP_OFFER, seat=give_up.asking_seat, refusal_demands=demands)
    return RequestAnswer(kind=RequestKind.GIVE_UP, seat=give_up.asking_seat)


def _playing_of(view: TableView) -> PlayingView:
    return present(present(view.hand).playing)


def _turn(asking: _Asking) -> AskAnswer:
    return _turn_ask(asking, present(asking.view.hand))


def _give_up(asking: _Asking) -> AskAnswer:
    request = _request_of(_playing_of(asking.view))
    return asking.ask([AGREE_TO_GIVE_UP_TOOL, DECLINE_GIVE_UP_TOOL], request=request)


def _kontra(asking: _Asking) -> AskAnswer:
    return asking.ask(_WORD_TOOLS, word=present(_playing_of(asking.view).kontra).my_word)


def _end_proposal(asking: _Asking) -> AskAnswer:
    proposal = present(present(asking.view.series).end_proposal)
    request = RequestAnswer(kind=RequestKind.END_SERIES, seat=proposal.proposer)
    return asking.ask([AGREE_TO_END_SERIES_TOOL, REFUSE_TO_END_SERIES_TOOL], request=request)


def _result(asking: _Asking) -> AskAnswer:
    result = present(asking.view.result)
    series = present(asking.view.series_number)
    return asking.ask([CONTINUE_AFTER_RESULT_TOOL], series=series, ordinal=result.ordinal)


def _series_end(asking: _Asking) -> AskAnswer:
    series = present(asking.view.series)
    settings = present(series.next_settings)
    return asking.ask([START_NEW_SERIES_TOOL, STOP_PLAYING_TOOL], series=series.number, settings=settings.revision)


_ASKS: Final[dict[WaitingCase, Callable[[_Asking], AskAnswer]]] = {
    WaitingCase.TURN: _turn,
    WaitingCase.GIVE_UP: _give_up,
    WaitingCase.KONTRA: _kontra,
    WaitingCase.END_PROPOSAL: _end_proposal,
    WaitingCase.RESULT: _result,
    WaitingCase.SERIES_END: _series_end,
}


def ask_answer_of(view: TableView) -> AskAnswer | None:
    """The ask of the viewer's seat, None while the table waits for nothing from it."""
    case = waiting_case(view)
    if case is None:
        return None
    own_seat = next(chair.seat for chair in view.chairs if chair.is_mine)
    return _ASKS[case](_Asking(view, case, own_seat))
