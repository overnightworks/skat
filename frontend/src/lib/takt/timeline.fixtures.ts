import type { Place, Pose } from "#lib/takt/timeline.ts";

/** Where on the page a pose draws a part that rests at `rests` in a frame turned as the place is. */
export function drawnAt(rests: Place, pose: Pose): Place {
    const frame = (rests.turn * Math.PI) / 180;
    return {
        x: rests.x + pose.x * Math.cos(frame) - pose.y * Math.sin(frame),
        y: rests.y + pose.x * Math.sin(frame) + pose.y * Math.cos(frame),
        turn: rests.turn + pose.turn,
        width: rests.width * pose.tall,
    };
}
