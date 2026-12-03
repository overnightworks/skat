from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from skat.engine.bock import BockOptions, BockOverlap, BockTrigger
from skat.engine.kontra import KontraDeadline, KontraOptions, KontraReach, KontraSayer
from skat.engine.ramsch import DurchmarschRule, JungfrauRule, RamschOptions, RamschScoring
from skat.engine.schieberamsch import GrandHandRule, PushingRule
from skat.table.records import (
    SERIES_LENGTH_MAX,
    SERIES_LENGTH_MIN,
    SERIES_LENGTH_STEP,
    GiveUpOptions,
    RamschOccasion,
    RamschSetting,
    TableOptions,
)

# The length of a series in games, as the sheet that opens a table and the one that changes the next series' settings
# name it.
SeriesLengthRequest = Annotated[
    int, Field(strict=True, ge=SERIES_LENGTH_MIN, le=SERIES_LENGTH_MAX, multiple_of=SERIES_LENGTH_STEP)
]


class KontraOptionsRequest(BaseModel):
    """The opener names all three Kontra choices or none."""

    model_config = ConfigDict(extra="forbid")

    sayer: KontraSayer
    reach: KontraReach
    deadline: KontraDeadline


class BockOptionsRequest(BaseModel):
    """The opener names the triggers, at least one and none twice, and their overlap."""

    model_config = ConfigDict(extra="forbid")

    triggers: Annotated[list[BockTrigger], Field(min_length=1)]
    overlap: BockOverlap

    @field_validator("triggers")
    @classmethod
    def _names_each_trigger_once(cls, triggers: list[BockTrigger]) -> list[BockTrigger]:
        if len(set(triggers)) != len(triggers):
            message = "a trigger is named once"
            raise ValueError(message)
        return triggers


class PushingOptionsRequest(BaseModel):
    """What a take, a push and the cards put back do in a Ramsch; `grand_hand` is off when left out."""

    model_config = ConfigDict(extra="forbid")

    rule: PushingRule
    grand_hand: GrandHandRule = GrandHandRule.OFF


class RamschOptionsRequest(BaseModel):
    """The opener names `occasion`, `scoring`, `jungfrau` and `durchmarsch` or none; `pushing` is optional."""

    model_config = ConfigDict(extra="forbid")

    occasion: Annotated[
        RamschOccasion,
        Field(
            description=(
                "When a Ramsch is played: `passed-in` when all three pass, `bock-rounds` in a round after each Bock "
                "round, `passed-in-and-bock-rounds` both; the Bock-round occasions need the table's Bock options "
                "(`options.bock`) too."
            )
        ),
    ]
    scoring: RamschScoring
    jungfrau: JungfrauRule
    durchmarsch: DurchmarschRule
    pushing: PushingOptionsRequest | None = None


class GiveUpOptionsRequest(BaseModel):
    """The special rules of giving up, each a switch, off when left out."""

    model_config = ConfigDict(extra="forbid")

    partner_agrees: Annotated[bool, Field(strict=True)] = GiveUpOptions().partner_agrees
    any_time: Annotated[bool, Field(strict=True)] = GiveUpOptions().any_time
    refusing_costs_schneider: Annotated[bool, Field(strict=True)] = GiveUpOptions().refusing_costs_schneider


class OptionsRequest(BaseModel):
    """The rule options an opener sets."""

    model_config = ConfigDict(extra="forbid")

    show_running_points: Annotated[bool, Field(strict=True)] = TableOptions().show_running_points
    kontra: KontraOptionsRequest | None = None
    bock: BockOptionsRequest | None = None
    ramsch: RamschOptionsRequest | None = None
    give_up: GiveUpOptionsRequest = GiveUpOptionsRequest()

    @model_validator(mode="after")
    def _bock_rounds_need_bock(self) -> Self:
        if self.ramsch is not None and self.ramsch.occasion.after_bock_rounds and self.bock is None:
            message = "a Ramsch round after each Bock round needs the table's Bock options"
            raise ValueError(message)
        return self


class KontraOptionsAnswer(BaseModel):
    sayer: KontraSayer
    reach: KontraReach
    deadline: KontraDeadline


class BockOptionsAnswer(BaseModel):
    triggers: list[BockTrigger]
    overlap: BockOverlap


class PushingOptionsAnswer(BaseModel):
    rule: PushingRule
    grand_hand: GrandHandRule


class RamschOptionsAnswer(BaseModel):
    occasion: RamschOccasion
    scoring: RamschScoring
    jungfrau: JungfrauRule
    durchmarsch: DurchmarschRule
    pushing: PushingOptionsAnswer | None


class GiveUpOptionsAnswer(BaseModel):
    partner_agrees: bool
    any_time: bool
    refusing_costs_schneider: bool


class OptionsAnswer(BaseModel):
    show_running_points: bool
    kontra: KontraOptionsAnswer | None
    bock: BockOptionsAnswer | None
    ramsch: RamschOptionsAnswer | None
    give_up: GiveUpOptionsAnswer


def ramsch_answer_of(ramsch: RamschSetting) -> RamschOptionsAnswer:
    pushing = (
        None if ramsch.pushing is None else PushingOptionsAnswer(rule=ramsch.pushing, grand_hand=ramsch.grand_hand)
    )
    return RamschOptionsAnswer(
        occasion=ramsch.occasion,
        scoring=ramsch.reckoning.scoring,
        jungfrau=ramsch.reckoning.jungfrau,
        durchmarsch=ramsch.reckoning.durchmarsch,
        pushing=pushing,
    )


def options_answer_of(options: TableOptions) -> OptionsAnswer:
    kontra, bock, ramsch = options.kontra, options.bock, options.ramsch
    return OptionsAnswer(
        show_running_points=options.show_running_points,
        kontra=None
        if kontra is None
        else KontraOptionsAnswer(sayer=kontra.sayer, reach=kontra.reach, deadline=kontra.deadline),
        bock=None
        if bock is None
        else BockOptionsAnswer(
            triggers=[trigger for trigger in BockTrigger if trigger in bock.triggers], overlap=bock.overlap
        ),
        ramsch=None if ramsch is None else ramsch_answer_of(ramsch),
        give_up=GiveUpOptionsAnswer(
            partner_agrees=options.give_up.partner_agrees,
            any_time=options.give_up.any_time,
            refusing_costs_schneider=options.give_up.refusing_costs_schneider,
        ),
    )


def ramsch_setting_of(ramsch: RamschOptionsRequest) -> RamschSetting:
    pushing = ramsch.pushing
    return RamschSetting(
        ramsch.occasion,
        RamschOptions(ramsch.scoring, ramsch.jungfrau, ramsch.durchmarsch),
        None if pushing is None else pushing.rule,
        GrandHandRule.OFF if pushing is None else pushing.grand_hand,
    )


def table_options_of(requested: OptionsRequest | None) -> TableOptions:
    if requested is None:
        return TableOptions()
    kontra, bock, ramsch = requested.kontra, requested.bock, requested.ramsch
    return TableOptions(
        show_running_points=requested.show_running_points,
        kontra=None if kontra is None else KontraOptions(kontra.sayer, kontra.reach, kontra.deadline),
        bock=None if bock is None else BockOptions(frozenset(bock.triggers), bock.overlap),
        ramsch=None if ramsch is None else ramsch_setting_of(ramsch),
        give_up=GiveUpOptions(
            partner_agrees=requested.give_up.partner_agrees,
            any_time=requested.give_up.any_time,
            refusing_costs_schneider=requested.give_up.refusing_costs_schneider,
        ),
    )
