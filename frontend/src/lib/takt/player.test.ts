// @vitest-environment jsdom
import { afterEach, describe, expect, it } from "vitest";
import { fade, letRest, move, placeOf } from "#lib/takt/player.ts";
import type { Pose } from "#lib/takt/timeline.ts";

const POSE: Pose = { x: 5, y: 270.04, turn: -6, wide: 1.2, tall: 1.1, opacity: 0.5 };
const FRAME_SECONDS = 1 / 60;
const COMPOSED_PROPERTIES = ["transform", "opacity"];
const NUMBER = /-?\d+(?:\.\d+)?/g;

// The numbers a written transform carries, in the order it carries them.
const numbersOf = (transform: Keyframe[string]): number[] =>
    [...String(transform).matchAll(NUMBER)].map(([number]) => Number(number));

// A part that keeps what it was asked to play instead of playing it.
function recordingPart() {
    const played: {
        frames: Keyframe[];
        milliseconds: number;
        waitsMilliseconds: number;
        after: FillMode;
        pseudoElement?: string | null;
        composite?: CompositeOperation;
    }[] = [];
    const started: Animation[] = [];
    const animate = (
        frames: Keyframe[],
        { duration, delay, fill, pseudoElement, composite }: KeyframeAnimationOptions,
    ): Animation => {
        played.push({
            frames,
            milliseconds: duration as number,
            waitsMilliseconds: delay as number,
            after: fill as FillMode,
            pseudoElement,
            composite,
        });
        started.push({} as Animation);
        return started.at(-1) as Animation;
    };
    return { played, started, part: { animate } };
}

describe("a moved part", () => {
    it("is played for the moment's length, a frame at most between two looks", () => {
        const { played, part } = recordingPart();

        move(part, () => POSE, 0.5);

        expect(played).toHaveLength(1);
        expect(played[0]?.milliseconds).toBe(500);
        expect(0.5 / ((played[0]?.frames.length as number) - 1)).toBeLessThanOrEqual(FRAME_SECONDS + Number.EPSILON);
    });

    it("is written as a transform and an opacity and nothing else", () => {
        const { played, part } = recordingPart();

        move(part, () => POSE, 0.5);

        for (const frame of played[0]?.frames ?? []) {
            expect(COMPOSED_PROPERTIES).toEqual(expect.arrayContaining(Object.keys(frame)));
            expect(frame.opacity).toBe(POSE.opacity);
        }
    });

    it("carries the pose's way, turn and size in its transform", () => {
        const { played, part } = recordingPart();
        const posed = [POSE.x, POSE.y, POSE.turn, POSE.wide, POSE.tall];

        move(part, () => POSE, 0.5);

        for (const frame of played[0]?.frames ?? [])
            expect(numbersOf(frame.transform)).toEqual(posed.map((number) => expect.closeTo(number, 1) as number));
    });

    it("follows its track from the cue to the end", () => {
        const { played, part } = recordingPart();

        move(part, (seconds) => ({ ...POSE, opacity: seconds }), 0.5);

        expect(played[0]?.frames[0]?.opacity).toBe(0);
        expect(played[0]?.frames.at(-1)?.opacity).toBeCloseTo(0.5);
    });
});

describe("a played part", () => {
    it("rests where the stylesheet puts it once its track has ended", () => {
        const { played, part } = recordingPart();

        move(part, () => POSE, 0.5);
        fade(part, () => 1, 0.5);

        expect(played.map(({ after }) => after)).toEqual(["none", "none"]);
        expect(played.map(({ pseudoElement }) => pseudoElement)).toEqual([undefined, undefined]);
    });

    it("stays as its track ends when it is held", () => {
        const { played, part } = recordingPart();

        move(part, () => POSE, 0.5, { stays: true });
        fade(part, () => 1, 0.5, { stays: true });

        expect(played.map(({ after }) => after)).toEqual(["forwards", "forwards"]);
    });

    it("is the pseudo-element that is meant", () => {
        const { played, part } = recordingPart();

        fade(part, () => 1, 0.5, { pseudoElement: "::after" });

        expect(played[0]?.pseudoElement).toBe("::after");
    });

    it("rests again with everything in it once it is let rest", () => {
        const ended: string[] = [];
        const held = ["face", "shade"].map((piece) => ({ cancel: () => ended.push(piece) }) as unknown as Animation);
        const asked: (GetAnimationsOptions | undefined)[] = [];

        letRest({
            getAnimations: (options) => {
                asked.push(options);
                return held;
            },
        });

        expect(ended).toEqual(["face", "shade"]);
        expect(asked).toEqual([{ subtree: true }]);
    });
});

describe("a part played to add", () => {
    it("is composed with what already plays on it, where any other play takes its place", () => {
        const { played, part } = recordingPart();

        move(part, () => POSE, 0.2);
        move(part, () => POSE, 0.2, { composite: "add" });

        expect(played.map(({ composite }) => composite)).toEqual(["replace", "add"]);
    });

    it("is written as a transform alone, so a dimmed part stays dimmed while it moves", () => {
        const { played, part } = recordingPart();

        move(part, () => POSE, 0.2, { composite: "add" });

        for (const frame of played[0]?.frames ?? []) expect(Object.keys(frame)).toEqual(["transform"]);
    });

    it("answers the animation it started, as a faded part does", () => {
        const { started, part } = recordingPart();

        const moved = move(part, () => POSE, 0.2, { composite: "add" });
        const faded = fade(part, () => 0.5, 0.2);

        expect([moved, faded]).toEqual(started);
        expect(moved).toBe(started[0]);
    });
});

describe("a part that starts later in its track", () => {
    // The track's look is the instant it is asked for, so a frame tells which instant drew it.
    const instant = (seconds: number): number => seconds;

    it("waits as its track draws it at its start, then is played from there to the end", () => {
        const { played, part } = recordingPart();

        fade(part, instant, 3, { startsAfter: 2.5 });

        const [{ frames, milliseconds, waitsMilliseconds, after }] = played as [(typeof played)[number]];
        expect(frames[0]?.opacity).toBe(2.5);
        expect(frames.at(-1)?.opacity).toBe(3);
        expect(waitsMilliseconds).toBe(2500);
        expect(milliseconds).toBe(500);
        expect(after).toBe("backwards");
    });

    it("is drawn a frame at most between two looks, for the time it moves alone", () => {
        const [late, atOnce] = [recordingPart(), recordingPart()];

        move(late.part, () => POSE, 3, { startsAfter: 2.5 });
        move(atOnce.part, () => POSE, 0.5);

        expect(late.played[0]?.frames).toHaveLength(atOnce.played[0]?.frames.length as number);
    });

    it("waits at its start and stays as its track ends when it is held", () => {
        const { played, part } = recordingPart();

        fade(part, instant, 3, { startsAfter: 2.5, stays: true });

        expect(played[0]?.after).toBe("both");
    });

    it.each([
        { held: "rests after it", stays: false, after: "none" },
        { held: "stays as it ends", stays: true, after: "forwards" },
    ] as const)(
        "leaves what already plays on it in effect until its start when it waits beneath, and $held",
        ({ stays, after }) => {
            const { played, part } = recordingPart();

            fade(part, instant, 3, { startsAfter: 2.5, stays, waitsBeneath: true });

            const [{ frames, waitsMilliseconds, after: filled }] = played as [(typeof played)[number]];
            expect(filled).toBe(after);
            expect(waitsMilliseconds).toBe(2500);
            expect(frames[0]?.opacity).toBe(2.5);
        },
    );

    it("waits no time when it starts with its track", () => {
        const { played, part } = recordingPart();

        fade(part, instant, 3);

        expect(played[0]?.waitsMilliseconds).toBe(0);
        expect(played[0]?.frames[0]?.opacity).toBe(0);
    });
});

describe("a faded part", () => {
    it("is written as an opacity alone, for the moment's length", () => {
        const { played, part } = recordingPart();

        fade(part, (seconds) => seconds * 2, 0.5);

        expect(played[0]?.milliseconds).toBe(500);
        expect(played[0]?.frames[0]).toEqual({ opacity: 0 });
        expect(played[0]?.frames.at(-1)).toEqual({ opacity: expect.closeTo(1) as number });
    });
});

describe("the place of an element", () => {
    afterEach(() => {
        document.body.replaceChildren();
    });

    // An element nested in one parent per transform before it, each drawn in the box the layout would give it.
    function nested(transforms: string[]): HTMLElement {
        let element: HTMLElement = document.body;
        for (const transform of transforms) {
            const child = document.createElement("div");
            child.style.transform = transform;
            child.style.width = "70px";
            child.getBoundingClientRect = () => ({ left: 100, top: 200, width: 80, height: 110 }) as DOMRect;
            element.append(child);
            element = child;
        }
        return element;
    }

    it("is the middle of its box and its laid-out width", () => {
        expect(placeOf(nested([""]))).toEqual({ x: 140, y: 255, width: 70, turn: 0 });
    });

    it.each([
        { name: "a quarter turn", transforms: ["matrix(0, 1, -1, 0, 0, 0)"], turn: 90 },
        { name: "a turn the other way", transforms: ["matrix(0.866025, -0.5, 0.5, 0.866025, 12, 4)"], turn: -30 },
        {
            name: "a turn in space",
            transforms: ["matrix3d(0, 1, 0, 0, -1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)"],
            turn: 90,
        },
        { name: "no transform", transforms: ["none"], turn: 0 },
        {
            name: "its own turn on the turn of the element around it",
            transforms: ["matrix(0, 1, -1, 0, 0, 0)", "matrix(0.866025, 0.5, -0.5, 0.866025, 0, 0)"],
            turn: 120,
        },
    ])("carries $name", ({ transforms, turn }) => {
        expect(placeOf(nested(transforms)).turn).toBeCloseTo(turn, 3);
    });
});
