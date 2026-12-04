import { afterEach, describe, expect, it } from "vitest";
import { agentsPanel, openAgentsPanel, resetAgentsPanel } from "./agentsPanel.svelte.ts";

describe("the agents panel", () => {
    afterEach(resetAgentsPanel);

    it("opens from either key and stays one open panel", () => {
        openAgentsPanel();
        openAgentsPanel();

        expect(agentsPanel.open).toBe(true);
    });

    it("closes with the table: no panel open and no control shown", () => {
        openAgentsPanel();
        agentsPanel.shown = true;

        resetAgentsPanel();

        expect([agentsPanel.open, agentsPanel.shown]).toEqual([false, false]);
    });
});
