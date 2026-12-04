from typing import TYPE_CHECKING, Annotated, Final, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from skat.engine.kontra import Word  # noqa: TC001 - pydantic reads the field type at runtime
from skat.engine.value import Level  # noqa: TC001 - pydantic reads the field type at runtime
from skat.table.game_list import GameEnding, RamschSeriesEntryView
from skat.table.game_sheet import CardState, DeclaredCount
from skat.table.records import OccupantKind  # noqa: TC001 - pydantic reads the field type at runtime
from skat.web.declaration_tokens import ANNOUNCEMENT_TOKENS, GAME_TOKENS, AnnouncementToken, GameToken
from skat.web.mcp import READ_SERIES_LIST_MARK, Exclusion, excluded
from skat.web.tables import TABLES_PATH, CardAnswer, SeatedCardAnswer, card_answer_of

if TYPE_CHECKING:
    from skat.table.game_cards import SeatedCard
    from skat.table.game_list import SeriesEntryView
    from skat.table.game_sheet import GameSheetView, SheetCard, SheetCards, SheetHand, SheetTrick
    from skat.table.service import TableService

# The table's list of finished games: `TABLES_PATH/{table_id}` plus this.
TABLE_LIST_SUFFIX: Final = "/list"


class SeriesEntryAnswer(BaseModel):
    kind: Literal["declared"]
    number: int
    declarer_name: str | None
    declarer_seat: int
    declarer_kind: OccupantKind | None
    game: GameToken
    hand: bool
    ouvert: bool
    announcement: AnnouncementToken
    demanded: AnnouncementToken
    levels: list[Level]
    settled_value: int
    score: int
    declarer_points: int
    kontra_word: Word | None
    bock_factor: int


class RamschSeriesSeatAnswer(BaseModel):
    name: str | None
    kind: OccupantKind | None
    score: int


class RamschSeriesEntryAnswer(BaseModel):
    kind: Literal["ramsch"]
    number: int
    seats: list[RamschSeriesSeatAnswer]
    loser_seats: list[int]
    durchmarsch_seat: int | None
    jungfrau: bool
    bock_factor: int
    pushes: int
    push_factor: int


class SeriesListAnswer(BaseModel):
    entries: list[Annotated[SeriesEntryAnswer | RamschSeriesEntryAnswer, Field(discriminator="kind")]]


def _entry_answer_of(entry: SeriesEntryView | RamschSeriesEntryView) -> SeriesEntryAnswer | RamschSeriesEntryAnswer:
    if isinstance(entry, RamschSeriesEntryView):
        return RamschSeriesEntryAnswer(
            kind="ramsch",
            number=entry.number,
            seats=[RamschSeriesSeatAnswer(name=seat.name, kind=seat.kind, score=seat.score) for seat in entry.seats],
            loser_seats=list(entry.loser_seats),
            durchmarsch_seat=entry.durchmarsch_seat,
            jungfrau=entry.jungfrau,
            bock_factor=entry.bock_factor,
            pushes=entry.pushes,
            push_factor=entry.push_factor,
        )
    declaration = entry.declaration
    return SeriesEntryAnswer(
        kind="declared",
        number=entry.number,
        declarer_name=entry.declarer_name,
        declarer_seat=entry.declarer_seat,
        declarer_kind=entry.declarer_kind,
        game=GAME_TOKENS[declaration.kind],
        hand=declaration.hand,
        ouvert=declaration.ouvert,
        announcement=ANNOUNCEMENT_TOKENS[declaration.announcement],
        demanded=ANNOUNCEMENT_TOKENS[entry.demanded],
        levels=list(entry.levels),
        settled_value=entry.settled_value,
        score=entry.score,
        declarer_points=entry.declarer_points,
        kontra_word=entry.kontra_word,
        bock_factor=entry.bock_factor,
    )


class SheetCardAnswer(BaseModel):
    card: CardAnswer
    state: CardState


class SheetHandAnswer(BaseModel):
    seat: int
    cards: list[SheetCardAnswer]


class SheetTrickAnswer(BaseModel):
    number: int
    cards: list[SeatedCardAnswer]
    taker_seat: int | None
    points: int | None


class SheetCardsAnswer(BaseModel):
    hands: list[SheetHandAnswer]
    skat: list[CardAnswer]
    laid_skat: list[CardAnswer]
    put_away: list[SeatedCardAnswer]
    tricks: list[SheetTrickAnswer]
    skat_takers: list[int]
    skat_points: int


class DeclaredCountAnswer(BaseModel):
    kind: Literal["declared"]
    declarer_seat: int
    declarer_points: int
    opponents_points: int
    ending: GameEnding
    ended_by_seat: int | None


class RamschCountAnswer(BaseModel):
    kind: Literal["ramsch"]
    seat_points: list[int]
    loser_seats: list[int]
    durchmarsch_seat: int | None


class GameSheetAnswer(BaseModel):
    number: int
    seat_names: list[str | None]
    count: Annotated[DeclaredCountAnswer | RamschCountAnswer, Field(discriminator="kind")]
    cards: SheetCardsAnswer | None


def _seated_answer_of(played: SeatedCard) -> SeatedCardAnswer:
    return SeatedCardAnswer(seat=played.seat, card=card_answer_of(played.card))


def _sheet_card_answer_of(held: SheetCard) -> SheetCardAnswer:
    return SheetCardAnswer(card=card_answer_of(held.card), state=held.state)


def _sheet_hand_answer_of(hand: SheetHand) -> SheetHandAnswer:
    return SheetHandAnswer(seat=hand.seat, cards=[_sheet_card_answer_of(held) for held in hand.cards])


def _sheet_trick_answer_of(trick: SheetTrick) -> SheetTrickAnswer:
    return SheetTrickAnswer(
        number=trick.number,
        cards=[_seated_answer_of(played) for played in trick.cards],
        taker_seat=trick.taker_seat,
        points=trick.points,
    )


def _cards_answer_of(cards: SheetCards) -> SheetCardsAnswer:
    return SheetCardsAnswer(
        hands=[_sheet_hand_answer_of(hand) for hand in cards.hands],
        skat=[card_answer_of(card) for card in cards.skat],
        laid_skat=[card_answer_of(card) for card in cards.laid_skat],
        put_away=[_seated_answer_of(put) for put in cards.put_away],
        tricks=[_sheet_trick_answer_of(trick) for trick in cards.tricks],
        skat_takers=list(cards.skat_takers),
        skat_points=cards.skat_points,
    )


def _sheet_answer_of(sheet: GameSheetView) -> GameSheetAnswer:
    count = sheet.count
    if isinstance(count, DeclaredCount):
        counted = DeclaredCountAnswer(
            kind="declared",
            declarer_seat=count.declarer_seat,
            declarer_points=count.declarer_points,
            opponents_points=count.opponents_points,
            ending=count.ending,
            ended_by_seat=count.ended_by_seat,
        )
    else:
        counted = RamschCountAnswer(
            kind="ramsch",
            seat_points=list(count.seat_points),
            loser_seats=list(count.loser_seats),
            durchmarsch_seat=count.durchmarsch_seat,
        )
    return GameSheetAnswer(
        number=sheet.number,
        seat_names=list(sheet.seat_names),
        count=counted,
        cards=None if sheet.cards is None else _cards_answer_of(sheet.cards),
    )


def create_game_list_router(tables: TableService) -> APIRouter:
    router = APIRouter()

    @router.get(
        TABLES_PATH + "/{table_id}" + TABLE_LIST_SUFFIX,
        responses={404: {"description": "No table has this id."}},
        openapi_extra=READ_SERIES_LIST_MARK,
    )
    async def read_series_list(table_id: str, response: Response) -> SeriesListAnswer:
        """Read the finished games of a table's current series, in the order played, the same for every caller: each
        entry has its `number` and `kind`, `declared` with the declarer, game, levels and `score` or `ramsch` with each
        seat's `score`; scores include the Kontra words, Bock and pushes.
        """
        response.headers["Cache-Control"] = "no-store"
        entries = await run_in_threadpool(tables.series_list, table_id)
        if entries is None:
            raise HTTPException(status_code=404, detail="table not found")
        return SeriesListAnswer(entries=[_entry_answer_of(entry) for entry in entries])

    @router.get(
        TABLES_PATH + "/{table_id}" + TABLE_LIST_SUFFIX + "/{number}",
        responses={404: {"description": "No table has this id, or the table's series has no game of this number."}},
        openapi_extra=excluded(Exclusion.GAME_SHEET),
    )
    async def read_game_sheet(table_id: str, number: int, response: Response) -> GameSheetAnswer:
        """Read one finished game of the series the list shows, the same for every caller.

        It has its `number` in the list, the `seat_names` stored with the game (null for a game stored before names
        were kept), what it `count`ed (the declarer's and the opponents' card points and how it `ended`, or each
        seat's points in a Ramsch) and its `cards`, or null for a game finished before games kept their cards. The
        cards are every seat's `hands` as dealt with what became of each card (`played`, `put-away` or `unplayed`),
        the `skat` as dealt with its card points in `skat_points`, summed by the server, the cards `put_away` with the
        seat that put each away, and the `tricks` in the order played, each with its cards from the lead on, its
        `taker_seat` and its card `points`, both null for a trick an early end interrupted. A Ramsch names the seats
        its skat counted for in `skat_takers`, and the skat as it lay when a Schieberamsch's take changed it in
        `laid_skat`, else empty. A 404 means no table has this id or its list has no game of this number; a table that
        has ended shows its last series that has games.
        """

        response.headers["Cache-Control"] = "no-store"
        sheet = await run_in_threadpool(tables.game_sheet, table_id, number)
        if sheet is None:
            raise HTTPException(status_code=404, detail="game not found")
        return _sheet_answer_of(sheet)

    return router
