from typing import TYPE_CHECKING, Final

from skat.table.playing import (
    AGREE_TO_GIVE_UP,
    DECLINE_GIVE_UP,
    GIVE_UP,
    PLAY_CARD,
    PLAY_OPEN,
    SHORTEN,
    THROW_DOWN,
    AgreeToGiveUpCommand,
    DeclineGiveUpCommand,
    GiveUpCommand,
    PlayCardCommand,
    PlayOpenCommand,
    ShortenCommand,
    ThrowDownCommand,
)
from skat.web.command_routes import command_route, command_router
from skat.web.declaration_tokens import AnnouncementToken
from skat.web.mcp import (
    AGREE_TO_GIVE_UP_MARK,
    DECLINE_GIVE_UP_MARK,
    GIVE_UP_GAME_MARK,
    PLAY_CARD_MARK,
    PLAY_OPEN_MARK,
    SHORTEN_GAME_MARK,
    THROW_DOWN_CARDS_MARK,
)
from skat.web.tables import (
    ANNOUNCEMENTS_OF_TOKEN,
    CardChoice,
    CommandId,
    CommandRequest,
    TableIdInPath,
    TableVersion,
    card_of,
)

if TYPE_CHECKING:
    from fastapi import APIRouter

    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A card played on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_CARD_SUFFIX: Final = "/card"
# The declarer's give-up on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_GIVE_UP_SUFFIX: Final = "/give-up"
# The declarer's shortening on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_SHORTEN_SUFFIX: Final = "/shorten"
# An opponent's open play on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_PLAY_OPEN_SUFFIX: Final = "/play-open"
# An opponent's yes to the declarer's give-up: `TABLES_PATH/{table_id}` plus this.
TABLE_GIVE_UP_AGREE_SUFFIX: Final = "/give-up/agree"
# An opponent's no to the declarer's give-up: `TABLES_PATH/{table_id}` plus this.
TABLE_GIVE_UP_DECLINE_SUFFIX: Final = "/give-up/decline"
# A side's throw-down on a table: `TABLES_PATH/{table_id}` plus this.
TABLE_THROW_DOWN_SUFFIX: Final = "/throw-down"


class PlayCardRequest(CardChoice):
    """A client names only the card and the version it saw: its seat and position come from the session."""

    command_id: CommandId
    version: TableVersion


class GiveUpRequest(CommandRequest):
    """A client names only the version it saw: it cannot send consent, and its seat comes from the session."""

    version: TableVersion


class ShortenRequest(CommandRequest):
    """A client names the version it saw and the level it demands, none by default: its seat comes from the session."""

    version: TableVersion
    claim: AnnouncementToken = AnnouncementToken.NONE


class PlayOpenRequest(CommandRequest):
    """A client names only the version it saw: its seat comes from the session, so it cannot play open for another."""

    version: TableVersion


class AgreeToGiveUpRequest(CommandRequest):
    """A client names only the version it saw: its seat comes from the session, so it cannot answer for another."""

    version: TableVersion


class DeclineGiveUpRequest(CommandRequest):
    """A client names only the version it saw: its seat comes from the session, so it cannot answer for another."""

    version: TableVersion


class ThrowDownRequest(CommandRequest):
    """A client names only the version it saw: its seat, and so its side, come from the session."""

    version: TableVersion


@command_route(TABLE_CARD_SUFFIX, PLAY_CARD, PLAY_CARD_MARK)
def play_card(table_id: TableIdInPath, body: PlayCardRequest) -> PlayCardCommand:
    """Play one card from your hand on your turn; take it from the ask's `legal_cards`."""
    return PlayCardCommand(command_id=body.command_id, table_id=table_id, version=body.version, card=card_of(body))


@command_route(TABLE_GIVE_UP_SUFFIX, GIVE_UP, GIVE_UP_GAME_MARK)
def give_up_game(table_id: TableIdInPath, body: GiveUpRequest) -> GiveUpCommand:
    """Give up the game for your side, as the declarer or an opponent; this cannot be undone. The table's give-up
    options decide whether it ends at once or another seat is asked first.
    """
    return GiveUpCommand(command_id=body.command_id, table_id=table_id, version=body.version)


@command_route(TABLE_SHORTEN_SUFFIX, SHORTEN, SHORTEN_GAME_MARK)
def shorten_game(table_id: TableIdInPath, body: ShortenRequest) -> ShortenCommand:
    """Shorten the game as the declarer: ask both opponents to end it now, optionally demanding a level as `claim`.
    They answer with agree_to_give_up and decline_give_up; one no plays the game on with your remaining cards open.
    """
    return ShortenCommand(
        command_id=body.command_id,
        table_id=table_id,
        version=body.version,
        claim=ANNOUNCEMENTS_OF_TOKEN[body.claim],
    )


@command_route(TABLE_PLAY_OPEN_SUFFIX, PLAY_OPEN, PLAY_OPEN_MARK)
def play_open(table_id: TableIdInPath, body: PlayOpenRequest) -> PlayOpenCommand:
    """Play open as an opponent: show that the declarer can take no further trick. If so, the game ends for the
    opponents; if not, the declarer is asked (agree_to_give_up or decline_give_up).
    """
    return PlayOpenCommand(command_id=body.command_id, table_id=table_id, version=body.version)


@command_route(TABLE_GIVE_UP_AGREE_SUFFIX, AGREE_TO_GIVE_UP, AGREE_TO_GIVE_UP_MARK)
def agree_to_give_up(table_id: TableIdInPath, body: AgreeToGiveUpRequest) -> AgreeToGiveUpCommand:
    """Say yes to the give-up, give-up offer, shortening or open play your ask names; the game ends at once. This
    cannot be undone.
    """
    return AgreeToGiveUpCommand(command_id=body.command_id, table_id=table_id, version=body.version)


@command_route(TABLE_GIVE_UP_DECLINE_SUFFIX, DECLINE_GIVE_UP, DECLINE_GIVE_UP_MARK)
def decline_give_up(table_id: TableIdInPath, body: DeclineGiveUpRequest) -> DeclineGiveUpCommand:
    """Say no to the give-up, shortening or open play your ask names: play goes on and the request counts as not
    made. Declining a give-up offer (`give_up_offer`) plays on too, but the game is then won only at the level its
    `refusal_demands` names, whatever ends it.
    """
    return DeclineGiveUpCommand(command_id=body.command_id, table_id=table_id, version=body.version)


@command_route(TABLE_THROW_DOWN_SUFFIX, THROW_DOWN, THROW_DOWN_CARDS_MARK)
def throw_down_cards(table_id: TableIdInPath, body: ThrowDownRequest) -> ThrowDownCommand:
    """Throw your cards down and end the game at once for your side; this cannot be undone. Your side keeps its
    completed tricks, the rest counts for the other side.
    """
    return ThrowDownCommand(command_id=body.command_id, table_id=table_id, version=body.version)


def create_playing_router(tables: TableService, presence: Presence, reactions: ReactionLog) -> APIRouter:
    return command_router(
        tables,
        presence,
        reactions,
        play_card,
        give_up_game,
        shorten_game,
        play_open,
        agree_to_give_up,
        decline_give_up,
        throw_down_cards,
    )
