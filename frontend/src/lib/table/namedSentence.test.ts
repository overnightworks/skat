import { describe, expect, it } from "vitest";
import { words } from "#lib/words.ts";
import { namedSentence, sentenceText } from "./namedSentence.ts";

describe("a sentence read as one text", () => {
    it.each([
        {
            case: "parted at a name",
            sentence: namedSentence(words["table.chooses"], "Anna"),
            text: words["table.chooses"]({ name: "Anna" }),
        },
        {
            case: "about nobody",
            sentence: words["table.waitingForPlayers"],
            text: words["table.waitingForPlayers"],
        },
    ])("reads a sentence $case as the page's language says it", ({ sentence, text }) => {
        expect(sentenceText(sentence)).toBe(text);
    });
});
