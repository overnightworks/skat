import { words } from "#lib/words.ts";

/** The line of the table's stream: whether it stands, and whether the server refused it for want of room among the account's pages. */
class Connection {
    connected = $state(true);
    #streamsFull = $state(false);

    /** What a lost line says, none while it stands. */
    get sentence(): string | null {
        if (this.connected) return null;
        return this.#streamsFull ? words["table.tooManyStreams"] : words["table.reconnecting"];
    }

    /** The line came up or went down; a line that is up forgets a refusal. */
    set(isConnected: boolean): void {
        this.connected = isConnected;
        if (isConnected) this.#streamsFull = false;
    }

    /** The server refused the stream: this account has too many pages open. */
    refuse(): void {
        this.#streamsFull = true;
    }

    /** The line stands, as on a table the page has just opened or left. */
    reset(): void {
        this.set(true);
    }
}

export const connection = new Connection();
