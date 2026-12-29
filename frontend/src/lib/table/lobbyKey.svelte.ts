import { resolve } from "$app/paths";
import type { ResolvedPathname } from "$app/types";
import { words } from "#lib/words.ts";
import { attentionMark } from "../../routes/(start)/tables.ts";

/** The number of the person's other tables that wait for her, from the table's stream; a lost stream sets it back to none, so a count is never stale. */
export const lobbyWaiting = $state({ count: 0 });

/** The key that takes a person home: its accessible name, where it leads, and the mark that counts the tables that wait, once any does. */
export interface LobbyKey {
    readonly name: string;
    readonly href: ResolvedPathname;
    readonly mark: string | null;
}

/** The lobby key for this many waiting tables. */
export function lobbyKey(waiting: number): LobbyKey {
    if (waiting === 0) return { name: words["table.lobby"], href: resolve("/(start)"), mark: null };
    return { name: words["table.lobbyWaiting"](waiting), href: resolve("/(start)"), mark: attentionMark(waiting) };
}
