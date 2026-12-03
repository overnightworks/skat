import type { MarkedPart } from "overnightworks-design";
import type { Bock, Options } from "../routes/(start)/tables.ts";
import {
    BOCK_OVERLAP_TOKENS,
    BOCK_TRIGGER_TOKENS,
    DURCHMARSCH_TOKENS,
    GRAND_HAND_TOKENS,
    JUNGFRAU_TOKENS,
    KONTRA_DEADLINE_TOKENS,
    KONTRA_REACH_TOKENS,
    KONTRA_SAYER_TOKENS,
    PUSHING_RULE_TOKENS,
    RAMSCH_OCCASION_TOKENS,
    RAMSCH_SCORING_TOKENS,
} from "#lib/wire.ts";
import { listFormat, words } from "#lib/words.ts";

type Token<Tokens extends readonly string[]> = Tokens[number];

export type RuleId =
    "points" | "kontra" | "ramsch" | "pushing" | "bock" | "giveUpPartner" | "giveUpAnyTime" | "giveUpRefusal";
// A chip stands for one rule that is on, one „Aufgeben“ chip for both special rules of giving up and one „Ablehnen“
// chip for the refusal; the table without any carries the one chip of the official rules.
export type ChipId =
    | Exclude<RuleId, "pushing" | "giveUpPartner" | "giveUpAnyTime" | "giveUpRefusal">
    | "giveUp"
    | "refusal"
    | "official";
// The Bock chip counts the games still to come, the running one included, and stands alone while none is pending.
export type RuleChip = { id: ChipId; word: string; count: { number: string; label: string } | null };
// A rule's settings are separate short texts, never one sentence. A table without any rule on names its rulebook in
// the one row of the official rules.
export type RuleRow = { id: RuleId | "official"; name: string; settings: string[] };
type HouseRuleRow = RuleRow & { id: RuleId };
export type TableRules = { chips: RuleChip[]; rows: RuleRow[] };

const KONTRA_SAYER_WORDS: Record<Token<typeof KONTRA_SAYER_TOKENS>, string> = {
    "any-opponent": words["rules.kontraSayerAnyOpponent"],
    "bidders-only": words["rules.kontraSayerBiddersOnly"],
};
const KONTRA_REACH_WORDS: Record<Token<typeof KONTRA_REACH_TOKENS>, string> = {
    "kontra-re": words["rules.kontraReachKontraRe"],
    "kontra-re-standings": words["rules.kontraReachKontraReStandings"],
    "up-to-hirsch": words["rules.kontraReachUpToHirsch"],
};
const KONTRA_DEADLINE_WORDS: Record<Token<typeof KONTRA_DEADLINE_TOKENS>, string> = {
    "own-card": words["rules.kontraDeadlineOwnCard"],
    "first-card": words["rules.kontraDeadlineFirstCard"],
};
// The Ramsch row is named by when the table plays it.
const RAMSCH_NAME_WORDS: Record<Token<typeof RAMSCH_OCCASION_TOKENS>, string> = {
    "passed-in": words["rules.nameRamsch"],
    "bock-rounds": words["rules.nameRamschBockRounds"],
    "passed-in-and-bock-rounds": words["rules.nameRamschPassedInAndBockRounds"],
};
const RAMSCH_SCORING_WORDS: Record<Token<typeof RAMSCH_SCORING_TOKENS>, string> = {
    points: words["rules.ramschScoringPoints"],
    "points-by-ten": words["rules.ramschScoringPointsByTen"],
    "skat-to-loser": words["rules.ramschScoringSkatToLoser"],
};
const JUNGFRAU_WORDS: Record<Token<typeof JUNGFRAU_TOKENS>, string> = {
    "doubles-loser": words["rules.jungfrauDoublesLoser"],
    off: words["rules.jungfrauOff"],
};
const DURCHMARSCH_WORDS: Record<Token<typeof DURCHMARSCH_TOKENS>, string> = {
    "wins-120": words["rules.durchmarschWins120"],
    "wins-120-flat": words["rules.durchmarschWins120Flat"],
    off: words["rules.durchmarschOff"],
};
const PUSHING_RULE_WORDS: Record<Token<typeof PUSHING_RULE_TOKENS>, string> = {
    "jacks-stay": words["rules.pushingJacksStay"],
    "jacks-may-go": words["rules.pushingJacksMayGo"],
    "no-doubling": words["rules.pushingNoDoubling"],
};
// A table that does not allow a Grand Hand says nothing about it.
const GRAND_HAND_WORDS: Record<Token<typeof GRAND_HAND_TOKENS>, string | null> = {
    allowed: words["rules.grandHandAllowed"],
    off: null,
};
const BOCK_TRIGGER_WORDS: Record<Token<typeof BOCK_TRIGGER_TOKENS>, string> = {
    "sixty-sixty": words["rules.bockTriggerSixtySixty"],
    "won-grand-hand": words["rules.bockTriggerWonGrandHand"],
    "lost-after-kontra": words["rules.bockTriggerLostAfterKontra"],
    re: words["rules.bockTriggerRe"],
    "passed-in": words["rules.bockTriggerPassedIn"],
    schneider: words["rules.bockTriggerSchneider"],
    schwarz: words["rules.bockTriggerSchwarz"],
    "total-ending-in-00": words["rules.bockTriggerTotalEndingIn00"],
};
const BOCK_OVERLAP_WORDS: Record<Token<typeof BOCK_OVERLAP_TOKENS>, string> = {
    append: words["rules.bockOverlapAppend"],
    multiply: words["rules.bockOverlapMultiply"],
    ignore: words["rules.bockOverlapIgnore"],
};

const CHIP_WORDS: Record<ChipId, string> = {
    points: words["rules.chipPoints"],
    kontra: words["rules.chipKontra"],
    ramsch: words["rules.chipRamsch"],
    bock: words["rules.chipBock"],
    giveUp: words["rules.chipGiveUp"],
    refusal: words["rules.chipRefusal"],
    official: words["rules.chipOfficial"],
};
// The rows a chip stands for; Schieberamsch is part of the Ramsch chip.
const CHIP_OF_ROW: Record<RuleId, Exclude<ChipId, "official"> | null> = {
    points: "points",
    kontra: "kontra",
    ramsch: "ramsch",
    pushing: null,
    bock: "bock",
    giveUpPartner: "giveUp",
    giveUpAnyTime: "giveUp",
    giveUpRefusal: "refusal",
};

const OFFICIAL_ROW: RuleRow = {
    id: "official",
    name: words["rules.nameOfficial"],
    settings: [words["rules.officialUnchanged"]],
};

function kontraRow(kontra: NonNullable<Options["kontra"]>): HouseRuleRow {
    return {
        id: "kontra",
        name: words["rules.nameKontra"],
        settings: [
            KONTRA_SAYER_WORDS[kontra.sayer],
            KONTRA_REACH_WORDS[kontra.reach],
            KONTRA_DEADLINE_WORDS[kontra.deadline],
        ],
    };
}

function ramschRow(ramsch: NonNullable<Options["ramsch"]>): HouseRuleRow {
    return {
        id: "ramsch",
        name: RAMSCH_NAME_WORDS[ramsch.occasion],
        settings: [
            RAMSCH_SCORING_WORDS[ramsch.scoring],
            JUNGFRAU_WORDS[ramsch.jungfrau],
            DURCHMARSCH_WORDS[ramsch.durchmarsch],
        ],
    };
}

function pushingRow(pushing: NonNullable<NonNullable<Options["ramsch"]>["pushing"]>): HouseRuleRow {
    return {
        id: "pushing",
        name: words["rules.namePushing"],
        settings: [PUSHING_RULE_WORDS[pushing.rule], GRAND_HAND_WORDS[pushing.grand_hand]].filter(
            (setting) => setting !== null,
        ),
    };
}

function bockRow(bock: NonNullable<Options["bock"]>): HouseRuleRow {
    return {
        id: "bock",
        name: words["rules.nameBock"],
        settings: [
            words["rules.bockTriggers"]({
                triggers: listFormat.format(bock.triggers.map((trigger) => BOCK_TRIGGER_WORDS[trigger])),
            }),
            BOCK_OVERLAP_WORDS[bock.overlap],
        ],
    };
}

// The rules that are on, in the order the picture draws them.
function rulesOf(options: Options): HouseRuleRow[] {
    const { kontra, ramsch, bock, give_up: giveUp } = options;
    const rules: (HouseRuleRow | null)[] = [
        options.show_running_points
            ? { id: "points", name: words["rules.namePoints"], settings: [words["rules.pointsFromTricks"]] }
            : null,
        kontra === null ? null : kontraRow(kontra),
        ramsch === null ? null : ramschRow(ramsch),
        ramsch?.pushing == null ? null : pushingRow(ramsch.pushing),
        bock === null ? null : bockRow(bock),
        giveUp.partner_agrees
            ? {
                  id: "giveUpPartner",
                  name: words["rules.nameGiveUpPartner"],
                  settings: [words["rules.giveUpPartnerAgrees"]],
              }
            : null,
        giveUp.any_time
            ? { id: "giveUpAnyTime", name: words["rules.nameGiveUpAnyTime"], settings: [words["rules.giveUpAnyTime"]] }
            : null,
        giveUp.refusing_costs_schneider
            ? {
                  id: "giveUpRefusal",
                  name: words["rules.nameGiveUpRefusal"],
                  settings: [words["rules.giveUpRefusal"], words["rules.giveUpRefusalAgain"]],
              }
            : null,
    ];
    return rules.filter((rule) => rule !== null);
}

function countOf(id: ChipId, bock: Bock | null): RuleChip["count"] {
    if (id !== "bock" || bock === null || bock.games_left === 0) return null;
    return { number: String(bock.games_left), label: words["rules.bockLeft"]({ count: bock.games_left }) };
}

// What every viewer reads of a table's rules: the chips on the felt and the rows of the sheet behind them.
export function tableRules(options: Options, bock: Bock | null): TableRules {
    const rows = rulesOf(options);
    const chipIds = [...new Set(rows.map((row) => CHIP_OF_ROW[row.id]).filter((id) => id !== null))];
    return {
        chips: (chipIds.length === 0 ? (["official"] as const) : chipIds).map((id) => ({
            id,
            word: CHIP_WORDS[id],
            count: countOf(id, bock),
        })),
        rows: rows.length === 0 ? [OFFICIAL_ROW] : rows,
    };
}

// What the plaque of a running game says of Bock: the factor that multiplies its list score.
export function bockLine(bock: Bock | null): readonly MarkedPart<"factor">[] | null {
    if (bock === null || bock.factor <= 1) return null;
    return words["bock.plaque"]({ factor: String(bock.factor) });
}
