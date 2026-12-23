// @vitest-environment jsdom
import { mount, unmount } from "svelte";
import { expect, it } from "vitest";
import { gameSheetView } from "#lib/gameSheet.ts";
import Course from "#lib/looks/lampe/Course.svelte";
import { RAMSCH_SHEET } from "#lib/series.fixtures.ts";

it("marks the initial in a seat's dot as a typed name only for a named seat", async () => {
    const view = gameSheetView(RAMSCH_SHEET, null);
    const course = { view, long: false, eyes: false, note: null, failed: false };
    const mounted = mount(Course, { target: document.body, props: { course } });

    const initials = [...document.querySelectorAll(".seat-eyes [role=img] span")];
    expect(initials.map((initial) => initial.classList.contains("typed-name"))).toEqual([true, false, true]);

    await unmount(mounted);
});
