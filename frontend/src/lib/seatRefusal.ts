import type { KitWords, MarkedPart } from "overnightworks-design";

// Why a person was refused a chair for an agent's sake: an agent sits there and she has not said yes to agents, with
// the page where she says it, or no list of who said yes is known.
export type SeatRefusal = { kind: "not-known-yes"; choiceUrl: string } | { kind: "agents-unavailable" };

// The refusal of a sit as the server's 409 body names it, or null for any other body.
export function seatRefusalOf(body: unknown): SeatRefusal | null {
    if (typeof body !== "object" || body === null || !("reason" in body)) return null;
    if (body.reason === "no-sharing-list") return { kind: "agents-unavailable" };
    if (body.reason === "not-everyone-agreed" && "choice_url" in body && typeof body.choice_url === "string") {
        return { kind: "not-known-yes", choiceUrl: body.choice_url };
    }
    return null;
}

// The kit's sentence for a refusal: its parts for the page to draw and where to link the marked word, which only a
// refusal with a link has.
export type SeatRefusalLine = {
    parts: readonly MarkedPart<"switch">[];
    /** The parts joined as plain text, for what is said aloud. */
    text: string;
    choiceUrl: string | null;
};

export function seatRefusalLine(refusal: SeatRefusal | null, kit: KitWords): SeatRefusalLine | null {
    if (refusal === null) return null;
    const parts: readonly MarkedPart<"switch">[] =
        refusal.kind === "not-known-yes" ? kit["seatRefusal.notKnownYes"] : [kit["seatRefusal.agentsUnavailable"]];
    return {
        parts,
        text: parts.map((part) => (typeof part === "string" ? part : part.text)).join(""),
        choiceUrl: refusal.kind === "not-known-yes" ? refusal.choiceUrl : null,
    };
}
