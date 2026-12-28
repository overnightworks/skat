/**
 * A sentence of the page's language about one player, parted at the player's name, so a box short of room shortens the
 * name alone.
 */
export interface NamedSentence {
    readonly before: string;
    readonly name: string;
    readonly after: string;
}

const NAME_GAP = "{name}";

/** `sentence`, said of `name`: what the page's language says before the name and after it, around the name. */
export function namedSentence(sentence: (gaps: { readonly name: string }) => string, name: string): NamedSentence {
    const [before, after] = sentence({ name: NAME_GAP }).split(NAME_GAP) as [string, string];
    return { before, name, after };
}
