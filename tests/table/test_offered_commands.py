from dataclasses import replace

import pytest

from skat.engine.deal import Deal
from skat.engine.declaration import Announcement
from skat.engine.giving_up import shorten
from skat.table.hand_abort import decide_agree_to_abort
from skat.table.hand_state import playing_of
from skat.table.offered_commands import OfferedCommand, offered_commands
from skat.table.playing import (
    GiveUpCommand,
    PlayOpenCommand,
    ShortenCommand,
    decide_give_up,
    decide_play_open,
    decide_shorten,
)
from skat.table.records import Actor, Series, TableRecord
from skat.table.series_end import decide_agree_to_end, decide_stop_playing
from skat.table.views import view_of
from tests.support.open_chairs import at_the_ramsch_start
from tests.support.played_game import (
    END_ASKED_AT,
    a_hand_with_an_open_chair_and_the_others_yes,
    a_whole_game,
    an_end_proposal,
    asked_by_an_opponent,
    asked_by_the_declarer,
    asked_to_shorten,
    between_games,
    declared_herz_hand,
    table_in,
)

DECLARER = "account-middlehand"
FOREHAND = "account-forehand"
REARHAND = "account-rearhand"
SEATED = (DECLARER, FOREHAND, REARHAND)
WATCHER = "account-watcher"

GIVE_UP = OfferedCommand.GIVE_UP
SHORTEN = OfferedCommand.SHORTEN
PLAY_OPEN = OfferedCommand.PLAY_OPEN
ABORT = OfferedCommand.AGREE_TO_ABORT_HAND
END_SERIES = OfferedCommand.AGREE_TO_END_SERIES
STOP = OfferedCommand.STOP_PLAYING


def after_cards(table: TableRecord, played: int) -> TableRecord:
    """The hand of `table` once the first `played` cards of a whole game are on the table."""
    plays = a_whole_game(table)[:played]
    return replace(table, progress=replace(table.progress, plays=plays))


def in_play(played: int = 0) -> TableRecord:
    return after_cards(table_in(declared_herz_hand()), played)


def with_an_open_chair(table: TableRecord, seat: int) -> TableRecord:
    chairs = tuple(replace(chair, occupant=None) if chair.seat == seat else chair for chair in table.chairs)
    return replace(table, chairs=chairs)


def with_other_hands(table: TableRecord) -> TableRecord:
    """The same seats and contract, the declarer holding the cards rearhand held."""
    dealt = table.hand
    swapped = Deal(forehand=dealt.forehand, middlehand=dealt.rearhand, rearhand=dealt.middlehand, skat=dealt.skat)
    return replace(table, hand=swapped)


def a_play(declarer, forehand, rearhand) -> dict[str, tuple[OfferedCommand, ...]]:
    return {DECLARER: declarer, FOREHAND: forehand, REARHAND: rearhand}


def everyone(*offers: OfferedCommand) -> dict[str, tuple[OfferedCommand, ...]]:
    return a_play(offers, offers, offers)


NOTHING = everyone()
A_GAME_IN_PLAY = a_play((GIVE_UP, SHORTEN), (GIVE_UP, PLAY_OPEN), (GIVE_UP, PLAY_OPEN))

CASES = {
    "a-declared-game": (in_play(), A_GAME_IN_PLAY),
    "a-partner-asked-for-his-yes": (asked_by_an_opponent(), NOTHING),
    "the-declarers-give-up-asked": (after_cards(asked_by_the_declarer(), 6), NOTHING),
    "an-open-play-the-declarer-answers": (asked_by_an_opponent(open_play=True), NOTHING),
    "his-shortening-asked-with-nine-cards": (after_cards(asked_to_shorten(), 3), a_play((GIVE_UP,), (), ())),
    "his-shortening-asked-with-eight-cards": (after_cards(asked_to_shorten(), 6), NOTHING),
    "a-ramsch": (at_the_ramsch_start(), NOTHING),
    "an-open-chair": (with_an_open_chair(in_play(), 3), a_play((ABORT,), (), (ABORT,))),
    "another-seats-vote-to-abort": (a_hand_with_an_open_chair_and_the_others_yes(her_agent_alone_sits=False), NOTHING),
    "between-two-games": (between_games(), everyone(END_SERIES)),
    "a-refused-proposal": (between_games(series=Series(12, 1, end_refused_by=frozenset({2}))), NOTHING),
    "another-seats-proposal-to-end": (between_games(proposal=an_end_proposal(2)), NOTHING),
    "the-series-end": (between_games(series=Series(12, 12)), everyone(STOP)),
}


@pytest.mark.parametrize(("table", "offers"), list(CASES.values()), ids=list(CASES))
def test_names_the_commands_each_viewer_may_start(table, offers):
    assert {account: offered_commands(table, account) for account in SEATED} == offers


@pytest.mark.parametrize("table", [table for table, _ in CASES.values()], ids=list(CASES))
def test_an_account_without_a_chair_is_offered_nothing(table):
    assert offered_commands(table, WATCHER) == ()


@pytest.mark.parametrize(("table", "offers"), list(CASES.values()), ids=list(CASES))
def test_a_viewers_view_carries_their_offers(table, offers):
    assert {account: view_of(table, account, frozenset()).offers for account in SEATED} == offers


def test_the_declarers_offers_do_not_tell_whether_his_game_is_already_won():
    after_eight_tricks = 24
    open_game = in_play(after_eight_tricks)
    won_game = after_cards(with_other_hands(table_in(declared_herz_hand())), after_eight_tricks)
    results = [shorten(playing_of(table), all_agreed=True).state.result.ending for table in (open_game, won_game)]
    assert len(set(results)) == 2

    assert offered_commands(open_game, DECLARER) == offered_commands(won_game, DECLARER) == (GIVE_UP, SHORTEN)


def _changes(table: TableRecord, account: str, command: OfferedCommand) -> bool:
    actor = Actor(account_id=account, display_name=account)
    ids = ("command-1", table.id.value, table.version)
    match command:
        case OfferedCommand.GIVE_UP:
            decided = decide_give_up(table, actor, GiveUpCommand(*ids))
        case OfferedCommand.SHORTEN:
            decided = decide_shorten(table, actor, ShortenCommand(*ids, claim=Announcement.NONE))
        case OfferedCommand.PLAY_OPEN:
            decided = decide_play_open(table, actor, PlayOpenCommand(*ids))
        case OfferedCommand.AGREE_TO_ABORT_HAND:
            if table.progress.abort_yes:
                return False
            decided = decide_agree_to_abort(table, actor)
        case OfferedCommand.AGREE_TO_END_SERIES:
            if table.series is not None and table.series.end_proposal is not None:
                return False
            decided = decide_agree_to_end(table, actor, END_ASKED_AT)
        case OfferedCommand.STOP_PLAYING:
            return decide_stop_playing(table, actor) is None
    return decided.table.version > table.version


@pytest.mark.parametrize("table", [table for table, _ in CASES.values()], ids=list(CASES))
def test_a_command_is_offered_exactly_when_its_decision_changes_the_table_and_no_question_of_it_stands(table):
    for account in (*SEATED, WATCHER):
        expected = tuple(command for command in OfferedCommand if _changes(table, account, command))

        assert offered_commands(table, account) == expected, account
