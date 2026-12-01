import { describe, expect, it } from "vitest";
import { words } from "#lib/words.ts";
import { attentionMark } from "../../routes/(start)/tables.ts";
import { lobbyKey } from "./lobbyKey.svelte.ts";

describe("the lobby key", () => {
    it.each([
        [0, words["table.lobby"], null],
        [1, words["table.lobbyWaiting"](1), attentionMark(1)],
        [12, words["table.lobbyWaiting"](12), attentionMark(12)],
    ])("is named and marked for %i waiting tables", (waiting, name, mark) => {
        expect(lobbyKey(waiting)).toEqual({ name, mark });
    });
});
