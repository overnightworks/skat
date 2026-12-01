import { afterEach, describe, expect, it } from "vitest";
import { words } from "#lib/words.ts";
import { connection } from "./connection.svelte.ts";

afterEach(() => {
    connection.reset();
});

describe("the line of the table's stream", () => {
    it("says nothing while the line stands", () => {
        expect(connection.sentence).toBeNull();
    });

    it("says it reconnects once the line is lost", () => {
        connection.set(false);

        expect(connection.sentence).toBe(words["table.reconnecting"]);
    });

    it("says too many pages once the streams are refused on a lost line", () => {
        connection.set(false);
        connection.refuse();

        expect(connection.sentence).toBe(words["table.tooManyStreams"]);
    });

    it("says nothing again once the line returns, and forgets the refusal", () => {
        connection.set(false);
        connection.refuse();
        connection.set(true);
        connection.set(false);

        expect(connection.sentence).toBe(words["table.reconnecting"]);
    });

    it("stands again after a reset", () => {
        connection.set(false);
        connection.refuse();
        connection.reset();

        expect(connection.sentence).toBeNull();
    });
});
