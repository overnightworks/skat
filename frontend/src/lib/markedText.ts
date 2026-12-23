import type { MarkedPart } from "overnightworks-design";

/** A marked sentence's parts joined as plain text. */
export function markedText(parts: readonly MarkedPart<string>[]): string {
    return parts.map((part) => (typeof part === "string" ? part : part.text)).join("");
}
