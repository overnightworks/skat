import { REACTION_TOKENS, TABLE_REACTION_SUFFIX, type ReactionAnswer } from "#lib/wire.ts";
import { words, type Key } from "#lib/words.ts";
import { post, type Table } from "./tables.ts";

// The catalog keys whose word is a plain text, which a name or a glyph is.
type TextKey = { [Name in Key]: (typeof words)[Name] extends string ? Name : never }[Key];

// What a person throws at the table: the id of an emote of the wire's tokens, or of an object a look draws. The page
// names, draws and sounds only the ones it knows; any other id is a silent tap on an object.
export type Reaction = NamedReaction | (string & Record<never, never>);

// The reactions the page can name: the wire's tokens, which are the emotes, and the four objects of today's looks,
// which the page names and sounds itself until a look carries its objects' names and sounds.
export type NamedReaction = (typeof REACTION_TOKENS)[number] | "cocktail" | "shell" | "coaster" | "lamp";

export type Thrown = ReactionAnswer;

// The catalog's name of each reaction, and the glyph an emote is drawn as; an object of the table is drawn by the table
// and has no glyph.
const REACTION_WORDS: Record<NamedReaction, { name: TextKey; mark: TextKey | null }> = {
    clap: { name: "table.reactionClap", mark: "table.reactionClapMark" },
    laugh: { name: "table.reactionLaugh", mark: "table.reactionLaughMark" },
    gasp: { name: "table.reactionGasp", mark: "table.reactionGaspMark" },
    fire: { name: "table.reactionFire", mark: "table.reactionFireMark" },
    cheers: { name: "table.reactionCheers", mark: "table.reactionCheersMark" },
    knock: { name: "table.reactionKnock", mark: "table.reactionKnockMark" },
    cocktail: { name: "table.objectCocktail", mark: null },
    shell: { name: "table.objectShell", mark: null },
    coaster: { name: "table.objectCoaster", mark: null },
    lamp: { name: "table.objectLamp", mark: null },
};

/** Whether the page can name the reaction; by own key, since an id such as `constructor` is well-formed. */
export function isNamed(reaction: Reaction): reaction is NamedReaction {
    return Object.hasOwn(REACTION_WORDS, reaction);
}

export function reactionName(reaction: NamedReaction): TextKey {
    return REACTION_WORDS[reaction].name;
}

/** The glyph of an emote; null for an object of the table. */
export function reactionMark(reaction: NamedReaction): TextKey | null {
    return REACTION_WORDS[reaction].mark;
}

/** The catalog's word for the reaction; nothing for one the page cannot name. */
export function spokenName(reaction: Reaction): string {
    return isNamed(reaction) ? words[reactionName(reaction)] : "";
}

/** The glyph an emote is drawn as on the felt; nothing for an object of the table, which the table draws. */
export function emoteGlyph(reaction: Reaction): string {
    const mark = isNamed(reaction) ? reactionMark(reaction) : null;
    return mark === null ? "" : words[mark];
}

/** What a screen reader says of the latest reaction: who threw it, if anyone, and what; nothing before the first. */
export function spokenOf(thrown: Thrown | undefined): string {
    return thrown === undefined ? "" : `${thrown.by_name ?? ""} ${spokenName(thrown.reaction)}`.trim();
}

/** The emotes of the tray, in the order the set lists them. */
export const EMOTES: readonly (typeof REACTION_TOKENS)[number][] = REACTION_TOKENS;

const EMOTE_IDS: ReadonlySet<Reaction> = new Set(EMOTES);

/** Whether the reaction is a tap on an object of a look, which the look draws, and no emote that flies. */
export function isTableObject(reaction: Reaction): boolean {
    return !EMOTE_IDS.has(reaction);
}

/** The tray's element id, which its key names as the element it opens. */
export const REACTION_TRAY_ID = "reaction-tray";

// The reactions `table` carries that `previous` did not. A page with no table before it, as after a reload or a dropped
// connection, plays none: a reaction thrown before it arrived is over.
export function reactionsBetween(previous: Table | undefined, table: Table): Thrown[] {
    if (previous === undefined) return [];
    const seen = new Set(previous.reactions.map((thrown) => thrown.number));
    return table.reactions.filter((thrown) => !seen.has(thrown.number));
}

// A refused or failed throw changes nothing; the person sees no table change and throws again.
export function throwReaction(id: string, reaction: Reaction): Promise<unknown> {
    return post(id, TABLE_REACTION_SUFFIX, { reaction });
}
