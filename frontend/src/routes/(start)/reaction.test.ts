import { afterEach, describe, expect, it, vi } from "vitest";
import { TABLE_ID } from "#lib/table.fixtures.ts";
import { OWN_SEAT, tableSeenFrom } from "#lib/tableSound.fixtures.ts";
import { REACTION_TOKENS, TABLE_REACTION_SUFFIX, TABLES_PATH, type ReactionAnswer } from "#lib/wire.ts";
import { words } from "#lib/words.ts";
import {
    EMOTES,
    emoteGlyph,
    isTableObject,
    reactionMark,
    reactionName,
    reactionsBetween,
    spokenName,
    spokenOf,
    throwReaction,
} from "./reaction.ts";

const thrown = (number: number): ReactionAnswer => ({ number, reaction: "fire", by_seat: 1, by_name: "Anna" });

describe("the reactions a table update brings", () => {
    it("are the ones the page did not show before", () => {
        const before = { ...tableSeenFrom(OWN_SEAT), reactions: [thrown(1), thrown(2)] };
        const after = { ...before, reactions: [thrown(2), thrown(3)] };

        expect(reactionsBetween(before, after)).toEqual([thrown(3)]);
    });

    it("are none for a page that has no table before it, whatever the table carries", () => {
        expect(reactionsBetween(undefined, { ...tableSeenFrom(OWN_SEAT), reactions: [thrown(1)] })).toEqual([]);
    });

    it("are none once the reactions have left the answer", () => {
        const before = { ...tableSeenFrom(OWN_SEAT), reactions: [thrown(1)] };

        expect(reactionsBetween(before, tableSeenFrom(OWN_SEAT))).toEqual([]);
    });
});

// The objects the page names itself until a look carries its objects' names; the wire lists only the emotes.
const OBJECTS_OF_TODAYS_LOOKS = ["cocktail", "shell", "coaster", "lamp"] as const;

describe("the emotes", () => {
    it.each(REACTION_TOKENS)("name %s in the catalog and draw it as a glyph, no object of the table", (reaction) => {
        expect(reactionName(reaction)).toMatch(/^table\.reaction/u);
        expect(emoteGlyph(reaction)).not.toBe("");
        expect(isTableObject(reaction)).toBe(false);
    });

    it("are what the tray offers, in the order the wire lists them", () => {
        expect(EMOTES).toEqual(REACTION_TOKENS);
    });
});

describe("the objects of today's looks", () => {
    it.each(OBJECTS_OF_TODAYS_LOOKS)(
        "name %s in the catalog and draw it as no glyph, an object of the table",
        (object) => {
            expect(reactionName(object)).toMatch(/^table\.object/u);
            expect(reactionMark(object)).toBeNull();
            expect(emoteGlyph(object)).toBe("");
            expect(isTableObject(object)).toBe(true);
        },
    );
});

describe.each(["unheard-of", "constructor"])("the reaction %s, which no source names", (token) => {
    it("is a tap on an object, with no glyph and no name", () => {
        expect([isTableObject(token), emoteGlyph(token), spokenName(token)]).toEqual([true, "", ""]);
    });

    it("is spoken as its thrower alone", () => {
        expect(spokenOf({ ...thrown(1), reaction: token })).toBe("Anna");
    });
});

describe("what a screen reader says of the latest reaction", () => {
    it("is nothing before the first", () => {
        expect(spokenOf(undefined)).toBe("");
    });

    it("names the thrower and the reaction", () => {
        expect(spokenOf(thrown(1))).toBe(`Anna ${words[reactionName("fire")]}`);
    });

    it("names the reaction alone for a watcher", () => {
        expect(spokenOf({ ...thrown(1), by_seat: null, by_name: null }).trim()).toBe(words[reactionName("fire")]);
    });
});

describe("throwing a reaction", () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("posts the reaction to the table", async () => {
        const fetching = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
        vi.stubGlobal("fetch", fetching);

        await throwReaction(TABLE_ID, "cheers");

        const [path, init] = fetching.mock.calls[0] as [string, RequestInit];
        expect([path, init.method, JSON.parse(init.body as string)]).toEqual([
            `${TABLES_PATH}/${TABLE_ID}${TABLE_REACTION_SUFFIX}`,
            "POST",
            { reaction: "cheers" },
        ]);
    });
});
