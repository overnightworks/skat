from typing import TYPE_CHECKING, Any, Final

from agents.calling import ControlOutcome
from agents.turn import StopOutcome
from sqlalchemy import (
    ARRAY,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from webauth.ports import AccountKind
from webauth.postgres import session_table

from skat.engine.bock import GAMES_IN_A_ROUND, BockOptions, BockOverlap, BockTrigger
from skat.engine.cards import Rank, Suit
from skat.engine.deal import Position
from skat.engine.declaration import Announcement
from skat.engine.games import GameKind
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschOptions, RamschScoring
from skat.engine.schieberamsch import GrandHandRule, PushingRule
from skat.table.look_ids import DEFAULT_TABLE_STYLE, LOOK_ID_PATTERN
from skat.table.records import (
    SERIES_LENGTH_MAX,
    SERIES_LENGTH_MIN,
    SERIES_LENGTH_STEP,
    BaguetteOptions,
    EndReason,
    GiveUpOptions,
    OccupantKind,
    RamschOccasion,
    RamschSetting,
    TableOptions,
    Visibility,
)
from skat.table.rule_sets import RULE_SET_NAME_MAX

if TYPE_CHECKING:
    from collections.abc import Iterable

    from sqlalchemy import Row

metadata = MetaData()

BOCK_TRIGGER_LIST: Final = ", ".join(f"'{trigger.value}'" for trigger in BockTrigger)
BOCK_ROUND_LIST: Final = ", ".join(str(games) for games in range(1, GAMES_IN_A_ROUND + 1))


def one_of(column: str, values: Iterable[str], name: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(f"'{value}'" for value in values)})", name=name)


def _ramsch_columns() -> tuple[Column[Any], ...]:
    return (
        Column("ramsch_occasion", Text),
        Column("ramsch_scoring", Text),
        Column("ramsch_jungfrau", Text),
        Column("ramsch_durchmarsch", Text),
        Column("ramsch_pushing", Text),
        Column("ramsch_grand_hand", Text),
    )


def _ramsch_checks(table_name: str) -> tuple[CheckConstraint, ...]:
    return (
        CheckConstraint(
            "num_nonnulls(ramsch_occasion, ramsch_scoring, ramsch_jungfrau, ramsch_durchmarsch) IN (0, 4)",
            name=f"{table_name}_ramsch_is_all_or_nothing",
        ),
        one_of(
            "ramsch_occasion",
            (occasion.value for occasion in RamschOccasion),
            f"{table_name}_ramsch_occasion_is_an_occasion",
        ),
        one_of(
            "ramsch_scoring",
            (scoring.value for scoring in RamschScoring),
            f"{table_name}_ramsch_scoring_is_a_scoring",
        ),
        one_of(
            "ramsch_jungfrau",
            (rule.value for rule in JungfrauRule),
            f"{table_name}_ramsch_jungfrau_is_a_jungfrau_rule",
        ),
        one_of(
            "ramsch_durchmarsch",
            (rule.value for rule in DurchmarschRule),
            f"{table_name}_ramsch_durchmarsch_is_a_durchmarsch_rule",
        ),
        one_of(
            "ramsch_pushing", (rule.value for rule in PushingRule), f"{table_name}_ramsch_pushing_is_a_pushing_rule"
        ),
        CheckConstraint(
            "ramsch_pushing IS NULL OR ramsch_occasion IS NOT NULL", name=f"{table_name}_ramsch_pushing_needs_a_ramsch"
        ),
        one_of(
            "ramsch_grand_hand",
            (rule.value for rule in GrandHandRule),
            f"{table_name}_ramsch_grand_hand_is_a_grand_hand_rule",
        ),
        CheckConstraint(
            "ramsch_grand_hand IS NULL OR ramsch_pushing IS NOT NULL",
            name=f"{table_name}_ramsch_grand_hand_needs_pushing",
        ),
    )


def option_columns(table_name: str) -> tuple[Column[Any] | CheckConstraint, ...]:
    """The columns that hold rule options and their checks, for `series` and `rule_sets` alike; a series stored before
    an option existed reads it as the official default.
    """
    return (
        Column("show_running_points", Boolean, nullable=False, server_default=false()),
        Column("kontra_sayer", Text),
        Column("kontra_reach", Text),
        Column("kontra_deadline", Text),
        Column("bock_triggers", ARRAY(Text)),
        Column("bock_overlap", Text),
        Column("give_up_partner_agrees", Boolean, nullable=False, server_default=false()),
        Column("give_up_any_time", Boolean, nullable=False, server_default=false()),
        Column("give_up_refusing_costs_schneider", Boolean, nullable=False, server_default=false()),
        # No check: a range on a new column would be a contraction for the release beside this one. The option's type
        # guards it, so a bad stored value raises where it is read.
        Column("baguette_penalty", SmallInteger),
        CheckConstraint(
            "num_nonnulls(kontra_sayer, kontra_reach, kontra_deadline) IN (0, 3)",
            name=f"{table_name}_kontra_is_all_or_nothing",
        ),
        one_of("kontra_sayer", (sayer.value for sayer in KontraSayer), f"{table_name}_kontra_sayer_is_a_sayer"),
        one_of("kontra_reach", (reach.value for reach in KontraReach), f"{table_name}_kontra_reach_is_a_reach"),
        one_of(
            "kontra_deadline",
            (deadline.value for deadline in KontraDeadline),
            f"{table_name}_kontra_deadline_is_a_deadline",
        ),
        CheckConstraint(
            "(bock_triggers IS NULL) = (bock_overlap IS NULL)", name=f"{table_name}_bock_is_all_or_nothing"
        ),
        CheckConstraint(
            f"cardinality(bock_triggers) >= 1 AND bock_triggers <@ ARRAY[{BOCK_TRIGGER_LIST}]::text[]",
            name=f"{table_name}_bock_triggers_are_triggers",
        ),
        one_of("bock_overlap", (overlap.value for overlap in BockOverlap), f"{table_name}_bock_overlap_is_an_overlap"),
        *_ramsch_columns(),
        *_ramsch_checks(table_name),
    )


def options_of(row: Row[Any]) -> TableOptions:
    """The options a stored row holds; its three Kontra columns are all set or all null, so are its two Bock columns."""
    kontra = None
    if row.kontra_sayer is not None and row.kontra_reach is not None and row.kontra_deadline is not None:
        kontra = KontraOptions(
            KontraSayer(row.kontra_sayer), KontraReach(row.kontra_reach), KontraDeadline(row.kontra_deadline)
        )
    bock = None
    if row.bock_triggers is not None and row.bock_overlap is not None:
        bock = BockOptions(
            frozenset(BockTrigger(trigger) for trigger in row.bock_triggers), BockOverlap(row.bock_overlap)
        )
    ramsch = None
    if row.ramsch_occasion is not None:
        ramsch = RamschSetting(
            RamschOccasion(row.ramsch_occasion),
            RamschOptions(
                RamschScoring(row.ramsch_scoring),
                JungfrauRule(row.ramsch_jungfrau),
                DurchmarschRule(row.ramsch_durchmarsch),
            ),
            None if row.ramsch_pushing is None else PushingRule(row.ramsch_pushing),
            GrandHandRule.OFF if row.ramsch_grand_hand is None else GrandHandRule(row.ramsch_grand_hand),
        )
    return TableOptions(
        show_running_points=row.show_running_points,
        kontra=kontra,
        bock=bock,
        ramsch=ramsch,
        give_up=GiveUpOptions(
            partner_agrees=row.give_up_partner_agrees,
            any_time=row.give_up_any_time,
            refusing_costs_schneider=row.give_up_refusing_costs_schneider,
        ),
        baguette=None if row.baguette_penalty is None else BaguetteOptions(row.baguette_penalty),
    )


def _ramsch_values(ramsch: RamschSetting | None) -> dict[str, object]:
    return {
        "ramsch_occasion": None if ramsch is None else ramsch.occasion.value,
        "ramsch_scoring": None if ramsch is None else ramsch.reckoning.scoring.value,
        "ramsch_jungfrau": None if ramsch is None else ramsch.reckoning.jungfrau.value,
        "ramsch_durchmarsch": None if ramsch is None else ramsch.reckoning.durchmarsch.value,
        "ramsch_pushing": None if ramsch is None or ramsch.pushing is None else ramsch.pushing.value,
        "ramsch_grand_hand": None if ramsch is None or ramsch.pushing is None else ramsch.grand_hand.value,
    }


def option_values(options: TableOptions) -> dict[str, object]:
    """The column values that store the options, as `options_of` reads them back."""
    kontra = options.kontra
    bock = options.bock
    return {
        "show_running_points": options.show_running_points,
        "kontra_sayer": None if kontra is None else kontra.sayer.value,
        "kontra_reach": None if kontra is None else kontra.reach.value,
        "kontra_deadline": None if kontra is None else kontra.deadline.value,
        # sorted by token, so the column reads the same however the request listed the triggers
        "bock_triggers": None if bock is None else sorted(trigger.value for trigger in bock.triggers),
        "bock_overlap": None if bock is None else bock.overlap.value,
        **_ramsch_values(options.ramsch),
        "give_up_partner_agrees": options.give_up.partner_agrees,
        "give_up_any_time": options.give_up.any_time,
        "give_up_refusing_costs_schneider": options.give_up.refusing_costs_schneider,
        "baguette_penalty": None if options.baguette is None else options.baguette.penalty,
    }


POSITION_TEXT: Final = {
    Position.FOREHAND: "forehand",
    Position.MIDDLEHAND: "middlehand",
    Position.REARHAND: "rearhand",
}
ANNOUNCEMENT_TEXT: Final = {
    Announcement.NONE: "none",
    Announcement.SCHNEIDER: "schneider",
    Announcement.SCHWARZ: "schwarz",
}


def standing_checks(table: str, aborted: str) -> tuple[CheckConstraint, ...]:
    """The checks on the standing state of a hand, named for `table`, whose column `aborted` says the hand ended by a
    vote: a give-up or shortening asked and its answers, the cards left open, and the votes to abort.
    """
    return (
        one_of("give_up_asked_by", POSITION_TEXT.values(), f"{table}_give_up_asker_is_a_position"),
        one_of("give_up_declined_by", POSITION_TEXT.values(), f"{table}_give_up_decliner_is_a_position"),
        CheckConstraint(
            "give_up_declined_by IS NULL OR give_up_asked_by IS NOT NULL", name=f"{table}_give_up_no_comes_with_an_ask"
        ),
        CheckConstraint(
            "give_up_declined_by <> give_up_asked_by", name=f"{table}_give_up_no_comes_from_another_position"
        ),
        one_of("give_up_claim", ANNOUNCEMENT_TEXT.values(), f"{table}_give_up_claim_is_an_announcement"),
        one_of("give_up_agreed_by", POSITION_TEXT.values(), f"{table}_give_up_agreer_is_a_position"),
        one_of("shortening_refused_by", POSITION_TEXT.values(), f"{table}_shortening_refuser_is_a_position"),
        CheckConstraint(
            "give_up_claim IS NULL OR give_up_asked_by IS NOT NULL", name=f"{table}_give_up_claim_comes_with_an_ask"
        ),
        CheckConstraint(
            "give_up_agreed_by IS NULL OR (give_up_claim IS NOT NULL AND give_up_agreed_by <> give_up_asked_by)",
            name=f"{table}_give_up_yes_is_to_a_shortening_by_another",
        ),
        CheckConstraint(
            "give_up_claim IS NULL OR give_up_declined_by IS NULL", name=f"{table}_a_shortening_ends_with_its_first_no"
        ),
        CheckConstraint(
            "NOT give_up_open OR (give_up_asked_by IS NOT NULL AND give_up_claim IS NULL"
            " AND give_up_declined_by IS NULL AND give_up_agreed_by IS NULL)",
            name=f"{table}_an_open_play_is_asked_of_the_declarer_alone",
        ),
        CheckConstraint(
            f"played_open <@ ARRAY[{', '.join(f"'{each}'" for each in POSITION_TEXT.values())}]::text[]"
            " AND array_position(played_open, NULL) IS NULL",
            name=f"{table}_played_open_are_positions",
        ),
        CheckConstraint(
            "abort_yes_seats <@ ARRAY[1, 2, 3]::smallint[] AND array_position(abort_yes_seats, NULL) IS NULL",
            name=f"{table}_abort_yes_are_seats",
        ),
        CheckConstraint(
            f"NOT {aborted} OR cardinality(abort_yes_seats) = 0", name=f"{table}_an_aborted_hand_holds_no_proposal"
        ),
    )


tables = Table(
    "tables",
    metadata,
    Column("id", Text, primary_key=True),
    Column("version", Integer, nullable=False),
    Column("dealer", SmallInteger),
    Column("ended_at", DateTime(timezone=True)),
    Column("end_reason", Text),
    Column("empty_seconds", Integer),
    Column("unplayed_days", Integer),
    Column("closed_by_name", Text),
    Column("visibility", Text, nullable=False, server_default=Visibility.OPEN.value),
    Column("style", Text, nullable=False, server_default=DEFAULT_TABLE_STYLE),
    Column("empty_since", DateTime(timezone=True)),
    # The time the table's version last changed, written with the version by the release that knows it: a version the
    # release before moves keeps the older time.
    Column("waiting_since", DateTime(timezone=True), nullable=False, server_default=func.now()),
    # The time the next ask's pulse falls due on the service's clock, written with the version by the release that
    # knows it: a version the release before moves keeps the older time, which the sweep judges against the wait.
    Column("ask_due_at", DateTime(timezone=True)),
    Column("last_played_at", DateTime(timezone=True)),
    Column("opener_name", Text),
    Column("series_number", SmallInteger, nullable=False, server_default="1"),
    # The trace of the request that moved the table to `traceparent_version`: a version that a release which does not
    # write the trace moves differs from `traceparent_version`, so it reads as untraced.
    Column("traceparent", Text),
    Column("traceparent_version", Integer),
    CheckConstraint("dealer BETWEEN 1 AND 3", name="tables_dealer_is_a_seat"),
    CheckConstraint("(ended_at IS NULL) = (end_reason IS NULL)", name="tables_end_time_comes_with_its_reason"),
    CheckConstraint(
        f"(empty_seconds IS NOT NULL) = (end_reason IS NOT DISTINCT FROM '{EndReason.EMPTY.value}')",
        name="tables_empty_seconds_only_for_an_empty_end",
    ),
    CheckConstraint("empty_seconds > 0", name="tables_empty_seconds_are_positive"),
    CheckConstraint(
        f"(unplayed_days IS NOT NULL) = (end_reason IS NOT DISTINCT FROM '{EndReason.UNPLAYED.value}')",
        name="tables_unplayed_days_only_for_an_unplayed_end",
    ),
    CheckConstraint("unplayed_days > 0", name="tables_unplayed_days_are_positive"),
    CheckConstraint(
        f"closed_by_name IS NULL OR end_reason IS NOT DISTINCT FROM '{EndReason.CLOSED.value}'",
        name="tables_closed_by_name_only_for_a_closed_end",
    ),
    CheckConstraint("char_length(closed_by_name) >= 1", name="tables_closed_by_name_is_not_empty"),
    CheckConstraint(
        "(dealer IS NULL) = (last_played_at IS NULL)", name="tables_a_dealt_table_has_its_last_played_time"
    ),
    CheckConstraint("ended_at IS NULL OR opener_name IS NULL", name="tables_an_ended_table_keeps_no_opener_name"),
    CheckConstraint("char_length(opener_name) >= 1", name="tables_opener_name_is_not_empty"),
    one_of("visibility", (visibility.value for visibility in Visibility), "tables_visibility_is_a_visibility"),
    CheckConstraint(f"style ~ '{LOOK_ID_PATTERN}'", name="tables_style_is_a_look_id"),
    CheckConstraint("series_number >= 1", name="tables_series_number_is_a_number"),
    one_of("end_reason", (reason.value for reason in EndReason), "tables_end_reason_is_a_reason"),
    Index("tables_by_ask_due", "ask_due_at", postgresql_where=text("ask_due_at IS NOT NULL")),
)

# One row per series of a table: the settings the series started with and its counters, proposal and Bock state. The
# row of the series that follows the one a table plays exists, with no deal, once a seat saved its settings; its
# `settings_revision` counts those saves.
series = Table(
    "series",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id), primary_key=True),
    Column("number", SmallInteger, primary_key=True),
    Column("length", SmallInteger),
    Column("deals", SmallInteger),
    Column("ended_early", Boolean, nullable=False, server_default=false()),
    Column("end_proposer", SmallInteger),
    Column("end_accepter", SmallInteger),
    Column("end_agreed", ARRAY(SmallInteger), nullable=False, server_default=text("'{}'")),
    Column("end_asked_at", DateTime(timezone=True)),
    Column("end_refused_by", ARRAY(SmallInteger), nullable=False, server_default=text("'{}'")),
    Column("new_series_asked_at", DateTime(timezone=True)),
    Column("settings_revision", SmallInteger, nullable=False, server_default="0"),
    *option_columns("series"),
    Column("bock_rounds", ARRAY(SmallInteger), nullable=False, server_default=text("'{}'")),
    Column("ramsch_round_games", SmallInteger, nullable=False, server_default="0"),
    CheckConstraint("number >= 1", name="series_number_counts_from_one"),
    CheckConstraint("(length IS NULL) = (deals IS NULL)", name="series_length_comes_with_deals"),
    CheckConstraint(
        f"length BETWEEN {SERIES_LENGTH_MIN} AND {SERIES_LENGTH_MAX} AND length % {SERIES_LENGTH_STEP} = 0",
        name="series_length_is_a_length",
    ),
    CheckConstraint("deals BETWEEN 0 AND length", name="series_deals_are_within_the_length"),
    CheckConstraint("length IS NOT NULL OR number = 1", name="series_numbers_only_with_a_length"),
    CheckConstraint("end_proposer BETWEEN 1 AND 3 AND end_accepter BETWEEN 1 AND 3", name="series_end_seats_are_seats"),
    CheckConstraint(
        "end_accepter IS NULL OR (end_proposer IS NOT NULL AND end_accepter <> end_proposer)",
        name="series_end_accepter_follows_a_proposer",
    ),
    CheckConstraint(
        "length IS NOT NULL OR (end_proposer IS NULL AND NOT ended_early)", name="series_end_needs_a_length"
    ),
    CheckConstraint("NOT ended_early OR end_proposer IS NULL", name="series_ended_early_holds_no_proposal"),
    CheckConstraint(
        f"bock_rounds <@ ARRAY[{BOCK_ROUND_LIST}]::smallint[] AND array_position(bock_rounds, NULL) IS NULL",
        name="series_bock_rounds_are_rounds_with_games_left",
    ),
    CheckConstraint(
        "bock_triggers IS NOT NULL OR cardinality(bock_rounds) = 0", name="series_bock_rounds_only_with_bock"
    ),
    CheckConstraint("ramsch_round_games >= 0", name="series_ramsch_round_games_are_not_negative"),
)

rule_sets = Table(
    "rule_sets",
    metadata,
    Column("id", Text, primary_key=True),
    Column("owner_account", Text, nullable=False),
    Column("name", Text, nullable=False),
    *option_columns("rule_sets"),
    CheckConstraint(f"char_length(name) BETWEEN 1 AND {RULE_SET_NAME_MAX}", name="rule_sets_name_is_a_name"),
    UniqueConstraint("owner_account", "name", name="rule_sets_one_name_per_owner"),
)

chairs = Table(
    "chairs",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id), primary_key=True),
    Column("seat", Integer, primary_key=True),
    Column("account_id", Text),
    Column("display_name", Text),
    Column("occupant_kind", Text),
    # Who an agent at this chair works for, as its token named them when it sat; it goes with the chair.
    Column("owner_account", Text),
    # The table version its seating produced, 0 while the chair is free: the occupant's stay, which
    # the member's window names. A release that seats without naming it leaves the previous value behind.
    Column("seated_at", Integer, nullable=False, server_default="0"),
    Column("ready", Boolean, nullable=False, server_default=false()),
    # The revision of the next series' settings a „Neue Serie“ was given on, written with the mark; a release that does
    # not know the revisions marks without it, so a mark whose revision is not the settings' current one stands for no
    # choice.
    Column("ready_settings", SmallInteger),
    # The accounts that held this chair in the running hand and left it; they no longer sit here, so a query of an
    # account's tables reads `account_id` and never counts them.
    Column("held_in_hand", ARRAY(Text), nullable=False, server_default=text("'{}'")),
    # The name of whoever last held this chair in the running hand and left it, while the chair stays open.
    Column("former_holder_name", Text),
    # The last statement of the account that sat here: it is read only while `turn_state_account` is still `account_id`,
    # since a release that frees a chair without naming these columns leaves them behind.
    Column("turn_state_account", Text),
    Column("turn_state_stopped", Text),
    Column("turn_state_thinking", Boolean),
    Column("turn_state_at", DateTime(timezone=True)),
    # The nudges made at one table version: the seats that nudged in order and the time of the last nudge. They count
    # only while `nudge_version` is the table's version, so nothing clears them.
    Column("nudge_version", Integer),
    Column("nudge_seats", ARRAY(SmallInteger)),
    Column("nudged_at", DateTime(timezone=True)),
    # The account that said it continues after each result: the word is read only while it is still `account_id`, since
    # a release that frees or reseats a chair without naming this column leaves it behind.
    Column("continue_account", Text),
    # The days an agent's runner keeps what it remembers of its stay, as its accept named them: read only while
    # `keep_account` is still `account_id`, since a release that frees or reseats a chair without naming these columns
    # leaves them behind.
    Column("keep_account", Text),
    Column("keep_days", Integer),
    CheckConstraint("account_id IS NOT NULL OR NOT ready", name="chairs_ready_only_when_occupied"),
    CheckConstraint("array_position(held_in_hand, NULL) IS NULL", name="chairs_held_in_hand_has_no_null"),
    CheckConstraint("(account_id IS NULL) = (occupant_kind IS NULL)", name="chairs_kind_only_when_occupied"),
    one_of("occupant_kind", (kind.value for kind in OccupantKind), "chairs_occupant_kind_is_a_kind"),
    CheckConstraint(
        f"owner_account IS NULL OR occupant_kind IS NOT DISTINCT FROM '{OccupantKind.AGENT.value}'",
        name="chairs_owner_only_of_an_agent",
    ),
    one_of(
        "turn_state_stopped",
        (outcome.value for outcome in StopOutcome),
        "chairs_turn_state_stopped_is_a_stop_outcome",
    ),
    CheckConstraint(
        "num_nonnulls(nudge_version, nudge_seats, nudged_at) IN (0, 3)", name="chairs_nudges_are_all_or_nothing"
    ),
    CheckConstraint(
        "cardinality(nudge_seats) >= 1 AND nudge_seats <@ ARRAY[1, 2, 3]::smallint[] AND seat <> ALL (nudge_seats)",
        name="chairs_nudge_seats_are_other_seats",
    ),
    Index("chairs_by_account", "account_id", postgresql_where=text("account_id IS NOT NULL")),
)

# An away member's chair hold: the deadline after which any pod frees the chair, on the database's clock.
chair_holds = Table(
    "chair_holds",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id, ondelete="CASCADE"), primary_key=True),
    Column("account_id", Text, primary_key=True),
    Column("due_at", DateTime(timezone=True), nullable=False),
    Index("chair_holds_by_due", "due_at"),
)

# A table's next-deal pause: the deadline after which any pod deals its next hand, on the database's clock.
next_deals = Table(
    "next_deals",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id, ondelete="CASCADE"), primary_key=True),
    Column("due_at", DateTime(timezone=True), nullable=False),
    Index("next_deals_by_due", "due_at"),
)

member_book = Table(
    "member_book",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id), primary_key=True),
    Column("agent_account", Text, primary_key=True),
    Column("epoch", Integer, nullable=False, server_default="0"),
    Column("invitation_id", Text),
    Column("invitation_expires_at", DateTime(timezone=True)),
    Column("owner_account", Text),
    Column("inviter_account", Text),
    Column("ended_outcome", Text),
    CheckConstraint(
        "(ended_outcome IS NULL AND num_nonnulls(invitation_id, invitation_expires_at, owner_account, inviter_account)"
        " IN (0, 4)) OR (ended_outcome IS NOT NULL AND invitation_expires_at IS NOT NULL"
        " AND inviter_account IS NOT NULL)",
        name="member_book_holds_an_invitation_or_an_ended_call",
    ),
    one_of("ended_outcome", (outcome.value for outcome in ControlOutcome), "member_book_ended_outcome_is_an_outcome"),
    CheckConstraint("epoch >= 0", name="member_book_epoch_is_not_negative"),
)

SKAT_HOLDER: Final = "skat"
SUIT_TEXT: Final = {Suit.KARO: "diamonds", Suit.HERZ: "hearts", Suit.PIK: "spades", Suit.KREUZ: "clubs"}
RANK_TEXT: Final = {
    Rank.SEVEN: "seven",
    Rank.EIGHT: "eight",
    Rank.NINE: "nine",
    Rank.TEN: "ten",
    Rank.JACK: "jack",
    Rank.QUEEN: "queen",
    Rank.KING: "king",
    Rank.ACE: "ace",
}
GAME_TEXT: Final = {
    GameKind.KARO: "karo",
    GameKind.HERZ: "herz",
    GameKind.PIK: "pik",
    GameKind.KREUZ: "kreuz",
    GameKind.GRAND: "grand",
    GameKind.NULL: "null",
}
SUIT_OF_TEXT: Final = {text: suit for suit, text in SUIT_TEXT.items()}
RANK_OF_TEXT: Final = {text: rank for rank, text in RANK_TEXT.items()}
POSITION_OF_TEXT: Final = {text: position for position, text in POSITION_TEXT.items()}
GAME_OF_TEXT: Final = {text: kind for kind, text in GAME_TEXT.items()}
ANNOUNCEMENT_OF_TEXT: Final = {text: announcement for announcement, text in ANNOUNCEMENT_TEXT.items()}


class StepLogRewrittenError(Exception):
    """The steps being saved do not continue the stored ones: an earlier step would change."""


def unstored_steps[Step](table_id: str, stored: tuple[Step, ...], steps: tuple[Step, ...]) -> tuple[Step, ...]:
    """The steps not yet stored; stored steps that are no prefix of `steps` raise."""
    if steps[: len(stored)] != stored:
        message = f"the steps saved for table {table_id} do not continue the stored ones"
        raise StepLogRewrittenError(message)
    return steps[len(stored) :]


hand_cards = Table(
    "hand_cards",
    metadata,
    Column("table_id", Text, ForeignKey(tables.c.id), primary_key=True),
    Column("suit", Text, primary_key=True),
    Column("rank", Text, primary_key=True),
    Column("holder", Text, nullable=False),
    one_of("suit", SUIT_TEXT.values(), "hand_cards_suit_is_a_suit"),
    one_of("rank", RANK_TEXT.values(), "hand_cards_rank_is_a_rank"),
    one_of("holder", (*POSITION_TEXT.values(), SKAT_HOLDER), "hand_cards_holder_is_a_holder"),
)


receipts = Table(
    "receipts",
    metadata,
    Column("account_id", Text, primary_key=True),
    Column("command_id", Text, primary_key=True),
    Column("command", Text, nullable=False),
    Column("payload", Text, nullable=False),
    Column("table_id", Text, nullable=False),
    Column("refusal", Text),
    Column("holder", Text),
    ForeignKeyConstraint(["table_id"], [tables.c.id]),
)

accounts = Table(
    "accounts",
    metadata,
    Column("id", Text, primary_key=True),
    Column("username", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("kind", Text, nullable=False),
    one_of("kind", (kind.value for kind in AccountKind), "accounts_kind_is_a_kind"),
)

# One browser that turned web push on: the address its maker's push service is posted to and the keys a message to it
# is encrypted for.
web_push_subscriptions = Table(
    "web_push_subscriptions",
    metadata,
    Column("id", Text, primary_key=True),
    Column("account_id", Text, nullable=False),
    Column("endpoint", Text, nullable=False, unique=True),
    Column("p256dh", Text, nullable=False),
    Column("auth", Text, nullable=False),
    Column("language", Text, nullable=False),
    Column("stored_at", DateTime(timezone=True), nullable=False),
    Index("web_push_subscriptions_by_account", "account_id", "stored_at"),
)

# webauth's table of sessions, which holds a session's id only as its hash; no domain table references accounts,
# because chairs, rule sets, the member book and receipts hold issuer subjects, some of which never signed in.
sessions = session_table(metadata, accounts.c.id)

# The revisions whose code may run on this database: `skat migrate` writes them in the transaction of its steps, and a
# process starts and stays ready only while its own revision is listed.
serving_revisions = Table(
    "serving_revisions",
    metadata,
    Column("revision", Text, primary_key=True),
)
