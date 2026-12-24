"""What an export says about a person, from what the store's one read found: every place that names her stands in
`data` as far as it is hers, and what it says about others, or lets someone act as her, is counted under `withheld`.
"""

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final

from webauth.ports import HeldExport, Withheld, WithheldReason

from skat.engine.deal import SEATS, positions_from
from skat.engine.declaration import Announcement
from skat.store.auction import auction_plans
from skat.store.game_list import DECLARED_KIND, RAMSCH_KIND, game_list, result_columns_of
from skat.store.hand_log import StepKind, encoded
from skat.store.passed_in_hands import passed_in_hand_from, passed_in_hands
from skat.store.schema import (
    ANNOUNCEMENT_TEXT,
    POSITION_TEXT,
    RANK_TEXT,
    SUIT_TEXT,
    accounts,
    chair_holds,
    chairs,
    member_book,
    receipts,
    rule_sets,
    web_push_subscriptions,
)
from skat.table.game_list import RamschEntry
from skat.table.hand_state import declaring_of, game_of, hands_now, pushing_of
from skat.table.records import GiveUpAsked, ShorteningAsked
from skat.table.rules import seat_of
from skat.table.send_away import SEND_AWAY_COMMAND

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from datetime import datetime

    from sqlalchemy import Row, Table
    from webauth.ports import ExportValue

    from skat.engine.cards import Card
    from skat.engine.deal import Deal, Position
    from skat.store.accounts import AccountRecord
    from skat.store.hand_log import StepRow
    from skat.table.game_cards import GameCards
    from skat.table.game_list import GameEntry
    from skat.table.records import Chair, TableRecord


@dataclass(frozen=True)
class NamedTable:
    """A table she opened or closed, with each of the two names it stores only where that name is hers."""

    table_id: str
    opened: bool
    closed: bool
    opener_name: str | None
    closed_by_name: str | None


@dataclass(frozen=True)
class FoundGame:
    """A finished game with her at one of its seats; `cards` is None for a game stored without them."""

    table_id: str
    series_number: int
    number: int
    finished_at: datetime | None
    seat: int
    entry: GameEntry
    cards: GameCards | None


@dataclass(frozen=True, kw_only=True)
class PersonPlaces:
    """Every place that names the subject, as one moment of the store holds it. `names` are the username and every
    name stored beside the subject; a column that holds a name alone is matched against them. `rows` holds, for each
    table with an id column, its rows that hold the subject in one. `live_tables` are those at which she holds a chair
    or left one in the running hand, `agents_tables` those at which only an agent of hers sits.
    """

    subject: str
    names: frozenset[str]
    account: AccountRecord | None
    rows: Mapping[Table, Sequence[Row[Any]]]
    receipts_of_others: Sequence[Row[Any]]
    tables: Sequence[NamedTable]
    live_tables: Sequence[TableRecord]
    agents_tables: Sequence[TableRecord]


class LeftOut(StrEnum):
    """The words of what an export withholds, in the order it lists them."""

    OTHER_ACCOUNT = "other_account"
    OTHER_RECEIPT = "other_receipt"
    PUSH_ADDRESS = "push_address"
    INVITATION_ID = "invitation_id"
    GAME_SEAT = "game_seat"
    HAND_SEAT = "hand_seat"
    SKAT = "skat"


# A push address and an invitation's id let their holder act as her; everything else is another's.
_SECRETS: Final = frozenset({LeftOut.PUSH_ADDRESS, LeftOut.INVITATION_ID})

type _Entry = dict[str, ExportValue]


def _given(**fields: ExportValue) -> _Entry:
    """The fields that hold something: no None and no empty list."""
    return {name: value for name, value in fields.items() if value is not None and value != []}


def _cards(cards: Iterable[Card]) -> list[_Entry]:
    return [{"suit": SUIT_TEXT[card.suit], "rank": RANK_TEXT[card.rank]} for card in cards]


def _rule_set(row: Row[Any]) -> _Entry:
    """A saved rule set: its name and each option its row stores."""
    options = {
        column.name: getattr(row, column.name)
        for column in rule_sets.columns
        if column.name not in {"id", "owner_account", "name"}
    }
    return {"name": row.name, "options": _given(**options)}


def _receipts(places: PersonPlaces, rows: Sequence[Row[Any]], left_out: Counter[LeftOut]) -> list[_Entry]:
    entries: list[_Entry] = []
    for row in rows:
        # A send-away's payload is its table and the account sent away, which the table already says.
        sent_away = row.command == SEND_AWAY_COMMAND
        agent = row.payload.removeprefix(f"{row.table_id}:") if sent_away else places.subject
        left_out[LeftOut.OTHER_ACCOUNT] += (row.holder is not None) + (agent != places.subject)
        payload = None if sent_away else row.payload
        entries.append(_given(command=row.command, table=row.table_id, refusal=row.refusal, payload=payload))
    left_out[LeftOut.OTHER_RECEIPT] += len(places.receipts_of_others)
    return entries


def _chair(places: PersonPlaces, row: Row[Any], left_out: Counter[LeftOut]) -> _Entry:
    subject = places.subject
    sits = row.account_id == subject
    left = subject in row.held_in_hand
    named = {
        row.account_id,
        row.owner_account,
        row.turn_state_account,
        row.continue_account,
        row.keep_account,
        *row.held_in_hand,
    }
    left_out[LeftOut.OTHER_ACCOUNT] += len(named - {subject, None})
    statement = None
    if row.turn_state_account == subject:
        statement = _given(
            stopped=row.turn_state_stopped, thinking=row.turn_state_thinking, stated_at=row.turn_state_at
        )
    return _given(
        table=row.table_id,
        seat=row.seat,
        seated=sits,
        name=row.display_name if sits else None,
        ready=True if sits and row.ready else None,
        turn_state=statement,
        continues=True if row.continue_account == subject else None,
        keep_days=row.keep_days if row.keep_account == subject else None,
        left_in_hand=True if left else None,
        former_holder_name=row.former_holder_name if left and row.former_holder_name in places.names else None,
        my_agent=True if row.owner_account == subject else None,
    )


def _invitation(subject: str, row: Row[Any], left_out: Counter[LeftOut]) -> _Entry:
    left_out[LeftOut.OTHER_ACCOUNT] += len(
        {row.agent_account, row.owner_account, row.inviter_account} - {subject, None}
    )
    left_out[LeftOut.INVITATION_ID] += row.invitation_id is not None
    ended = row.ended_outcome is not None
    as_agent = row.agent_account == subject
    return _given(
        table=row.table_id,
        as_agent=True if as_agent else None,
        as_owner=True if row.owner_account == subject else None,
        as_inviter=True if row.inviter_account == subject else None,
        epoch=row.epoch if as_agent else None,
        expires_at=None if ended else row.invitation_expires_at,
        outcome=row.ended_outcome,
        ended_at=row.invitation_expires_at if ended else None,
    )


def _answers(table: TableRecord, position: Position, *, shared: bool) -> list[str]:
    """What the seat at `position` said about the running or last hand, beside its steps. At a chair another account
    sat on in this hand, the answers that can stay with a chair through a change of sitter are left out.
    """
    progress = table.progress
    asked = progress.give_up
    gave_up = isinstance(asked, GiveUpAsked) and asked.asker is position
    open_play = isinstance(asked, GiveUpAsked) and asked.open_play
    said = [
        ("asked-to-give-up", gave_up and not open_play),
        # A wrong open play waits for the declarer's answer as a request too, but its player asked for no give-up.
        ("asked-by-open-play", gave_up and open_play),
        ("asked-to-shorten", isinstance(asked, ShorteningAsked) and asked.asker is position),
        ("declined-give-up", isinstance(asked, GiveUpAsked) and asked.declined_by is position),
        ("agreed-to-shorten", isinstance(asked, ShorteningAsked) and asked.agreed_by is position),
    ]
    kept_at_the_chair = [
        ("refused-to-shorten", progress.shortening_refused_by is position),
        ("played-open", position in progress.played_open),
        *(sorted((f"no-{each.word.value}", each.position is position) for each in progress.no_words)),
    ]
    return [word for word, hers in [*said, *([] if shared else kept_at_the_chair)] if hers]


def _refused_the_end(table: TableRecord) -> frozenset[int]:
    """The seats whose no to ending the series stands. It stays with a chair through a change of sitter and no mark says
    whether one happened, so it is no answer of who sits there; a no she tapped herself stands in her receipts.
    """
    return frozenset[int]() if table.series is None else table.series.end_refused_by


def _votes(table: TableRecord, seat: int) -> list[str]:
    """How the seat voted to abort the hand or to end the series."""
    proposal = None if table.series is None else table.series.end_proposal
    said = [
        ("voted-to-abort", seat in table.progress.abort_yes),
        ("proposed-series-end", proposal is not None and proposal.proposer == seat),
        ("agreed-to-series-end", proposal is not None and seat in proposal.agreed - {proposal.proposer}),
    ]
    return [word for word, hers in said if hers]


def _seats_that_acted(table: TableRecord) -> set[int]:
    """The seats that stored a vote or a nudge at a table without a hand."""
    proposal = None if table.series is None else table.series.end_proposal
    agreed = frozenset[int]() if proposal is None else proposal.agreed
    nudgers = {seat for chair in table.chairs if chair.nudges is not None for seat in chair.nudges.nudgers}
    return {*agreed, *_refused_the_end(table), *nudgers}


def _nudged(table: TableRecord, own: Chair) -> list[int]:
    """The seats she nudged: a nudge made before she sat down was an earlier sitter's."""
    return [
        chair.seat
        for chair in table.chairs
        if chair.nudges is not None and own.seat in chair.nudges.nudgers and chair.nudges.version >= own.seated_at
    ]


def _shared(table: TableRecord, own: Chair, subject: str) -> bool:
    """Whether another account may have sat on her chair in this hand. A step and most of what stays with a chair name
    no account, so what that sitter did cannot be told from what she did. A passed-in hand keeps its steps and drops the
    marks of who left a chair, so each of its chairs may have had another sitter.
    """
    passed_in = table.hand is None and bool(table.progress.auction)
    return passed_in or any(mark.seat == own.seat and mark.account_id != subject for mark in table.progress.seats_held)


def _count_left_out_of_hand(
    table: TableRecord, hers_alone: int | None, dealt: bool, left_out: Counter[LeftOut]
) -> None:
    """Counts the seats not hers alone that hold cards, steps, a vote or a nudge, and the skat."""
    others = set(SEATS) if dealt else _seats_that_acted(table)
    left_out[LeftOut.HAND_SEAT] += len(others - {hers_alone})
    left_out[LeftOut.SKAT] += table.hand is not None


def _still_held(table: TableRecord, deal: Deal, position: Position) -> list[Card]:
    """The cards dealt to the seat at `position` that it holds now."""
    held = hands_now(deal, declaring_of(table), game_of(table), pushing_of(table))[position]
    return [card for card in deal.hands[position] if card in held]


def _own_steps(steps: Sequence[StepRow], position: Position, *, declarer: bool) -> list[_Entry]:
    """The stored steps of the seat at `position`; the declarer's take, put-back and declaration name none."""
    return [
        _given(**{name: value for name, value in asdict(step).items() if name not in _NO_STEP_FACTS})
        | {"kind": step.kind.value}
        for step in steps
        if step.position == POSITION_TEXT[position]
        or (declarer and step.position is None and step.kind is not StepKind.DEAL)
    ]


def _held_at(table: TableRecord, position: Position, steps: Sequence[StepRow], *, shared: bool) -> _Entry:
    """What the running or last hand holds for the seat at `position`: its cards, steps, claim and demand. At a chair
    another account sat on, of the cards only those still held are hers, and no step or demand is.
    """
    declaring = declaring_of(table)
    declarer = declaring is not None and declaring.declarer is position
    asked = table.progress.give_up
    demanded = table.progress.give_up_demanded
    cards = None
    if table.hand is not None:
        cards = _still_held(table, table.hand, position) if shared else table.hand.hands[position]
    return _given(
        cards=None if cards is None else _cards(cards),
        steps=[] if shared else _own_steps(steps, position, declarer=declarer),
        claim=ANNOUNCEMENT_TEXT[asked.claim]
        if isinstance(asked, ShorteningAsked) and asked.asker is position
        else None,
        demanded=ANNOUNCEMENT_TEXT[demanded] if declarer and not shared and demanded is not Announcement.NONE else None,
    )


def _hand(places: PersonPlaces, table: TableRecord, left_out: Counter[LeftOut]) -> _Entry | None:
    """Her part of the table's hand and votes, by the seat she holds; a chair she left counts as another's, and one
    that may hold another account's acts counts as another's beside what is hers.
    """
    own = seat_of(table, places.subject)
    shared = own is not None and _shared(table, own, places.subject)
    steps = encoded(table)
    hers_alone = None if own is None or shared or own.seat in _refused_the_end(table) else own.seat
    _count_left_out_of_hand(table, hers_alone, table.hand is not None or bool(steps), left_out)
    # Before the first deal a seat holds nothing and has nothing to answer, vote or nudge about.
    if own is None or table.dealer is None:
        return None
    position = positions_from(table.dealer)[own.seat]
    said = [*_answers(table, position, shared=shared), *_votes(table, own.seat)]
    entry = _given(answers=said, nudged=_nudged(table, own)) | _held_at(table, position, steps, shared=shared)
    return {"table": table.id.value, "seat": own.seat} | entry if entry else None


_NO_STEP_FACTS: Final = frozenset({"kind", "position", "traceparent"})


def _outcome(entry: GameEntry, seat: int) -> _Entry:
    """What the game came to for the seat."""
    if isinstance(entry, RamschEntry):
        return _given(
            kind=RAMSCH_KIND,
            points=entry.seat_points[seat - 1],
            score=entry.seat_scores[seat - 1],
            durchmarsch=True if entry.durchmarsch_seat == seat else None,
        )
    return _given(
        kind=DECLARED_KIND,
        ended=entry.ending.value if entry.ended_by_seat == seat else None,
        declarer=_given(**result_columns_of(entry)) if entry.declarer_seat == seat else None,
    )


def _card_play(cards: GameCards | None, seat: int) -> _Entry:
    """The seat's own cards of a finished game: as dealt, as it put them away and as it played them."""
    if cards is None:
        return {}
    return _given(
        cards=_cards(cards.hands[seat - 1]),
        put_away=_cards(put.card for put in cards.put_away if put.seat == seat),
        plays=[
            {"trick": trick, "place": place} | _cards([played.card])[0]
            for trick, played_cards in enumerate(cards.tricks, start=1)
            for place, played in enumerate(played_cards, start=1)
            if played.seat == seat
        ],
    )


def _game(game: FoundGame, left_out: Counter[LeftOut]) -> _Entry:
    left_out[LeftOut.GAME_SEAT] += len(SEATS) - 1
    if game.cards is not None:
        left_out[LeftOut.SKAT] += bool(game.cards.skat) + bool(game.cards.laid_skat)
    return (
        _given(
            table=game.table_id,
            series=game.series_number,
            number=game.number,
            finished_at=game.finished_at,
            seat=game.seat,
            name=game.entry.seat_names[game.seat - 1],
        )
        | _outcome(game.entry, game.seat)
        | _card_play(game.cards, game.seat)
    )


def _passed_in_hand(subject: str, row: Row[Any], left_out: Counter[LeftOut]) -> _Entry:
    """The hand all three passed in with her at one of its seats."""
    hand = passed_in_hand_from(row)
    seat = hand.seat_accounts.index(subject) + 1
    left_out[LeftOut.GAME_SEAT] += len(SEATS) - 1
    return _given(
        table=row.table_id,
        series=row.series_number,
        after_game=hand.after_game,
        seat=seat,
        name=hand.seat_names[seat - 1],
    )


def _account(places: PersonPlaces, _rows: Sequence[Row[Any]], _left_out: Counter[LeftOut]) -> ExportValue:
    account = places.account
    if account is None:
        return None
    return {"username": account.username, "role": account.role, "kind": account.kind.value}


def _push_subscriptions(_places: PersonPlaces, rows: Sequence[Row[Any]], left_out: Counter[LeftOut]) -> ExportValue:
    left_out[LeftOut.PUSH_ADDRESS] += len(rows)
    return [{"language": row.language, "stored_on": row.stored_at.astimezone(UTC).date().isoformat()} for row in rows]


type _Section = Callable[[PersonPlaces, Sequence[Row[Any]], Counter[LeftOut]], ExportValue]


def _sections_by_table(games: Sequence[FoundGame]) -> Mapping[Table, tuple[str, _Section]]:
    """The section of each table with an id column, from the rows that name her; the account is shown as the read reads
    it, and the games as `games` holds them.
    """
    return {
        accounts: ("account", _account),
        rule_sets: ("rule_sets", lambda _places, rows, _left_out: [_rule_set(row) for row in rows]),
        web_push_subscriptions: ("push_subscriptions", _push_subscriptions),
        auction_plans: (
            "auction_plans",
            lambda _places, rows, _left_out: [
                _given(table=row.table_id, seat=row.seat, kind=row.kind, value=row.value, mode=row.mode) for row in rows
            ],
        ),
        receipts: ("receipts", _receipts),
        chairs: ("chairs", lambda places, rows, left_out: [_chair(places, row, left_out) for row in rows]),
        chair_holds: (
            "chair_holds",
            lambda _places, rows, _left_out: [{"table": row.table_id, "due_at": row.due_at} for row in rows],
        ),
        member_book: (
            "invitations",
            lambda places, rows, left_out: [_invitation(places.subject, row, left_out) for row in rows],
        ),
        game_list: ("games", lambda _places, _rows, left_out: [_game(game, left_out) for game in games]),
        passed_in_hands: (
            "passed_in_hands",
            lambda places, rows, left_out: [_passed_in_hand(places.subject, row, left_out) for row in rows],
        ),
    }


def _sections(places: PersonPlaces, games: Sequence[FoundGame], left_out: Counter[LeftOut]) -> dict[str, ExportValue]:
    by_table = _sections_by_table(games)
    without = sorted(table.name for table in places.rows.keys() - by_table.keys())
    if without:
        # The message names tables and no person: it ends up in the log of the failed request.
        message = f"the export has no section for the tables {', '.join(without)}"
        raise LookupError(message)
    sections = {name: section(places, places.rows[table], left_out) for table, (name, section) in by_table.items()}
    hands = [_hand(places, table, left_out) for table in places.live_tables]
    return sections | {
        "tables": [
            _given(
                table=each.table_id,
                opened=each.opened,
                closed=each.closed,
                opener_name=each.opener_name,
                closed_by_name=each.closed_by_name,
            )
            for each in places.tables
        ],
        "hands": [hand for hand in hands if hand is not None],
    }


def export_of(places: PersonPlaces, games: Sequence[FoundGame]) -> HeldExport:
    """The export of what the read found and of the games read with their cards; an empty section and a word that
    withholds nothing are left out.
    """
    left_out: Counter[LeftOut] = Counter()
    data = {name: section for name, section in _sections(places, games, left_out).items() if section}
    withheld = tuple(
        Withheld(word.value, left_out[word], WithheldReason.SECRET if word in _SECRETS else WithheldReason.OTHERS)
        for word in LeftOut
        if left_out[word]
    )
    return HeldExport(data=data, files=(), withheld=withheld)
