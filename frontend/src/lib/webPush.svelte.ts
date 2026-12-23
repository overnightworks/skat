/** The device keeps the person's choice and Skat's row of its subscription under these keys. */
export const WANTED_KEY = "skat.webPush.wanted";
export const ROW_KEY = "skat.webPush.row";

/** What the switch shows. */
export interface PushSwitch {
    /** Whether this device can ring. */
    readonly on: boolean;
    readonly busy: boolean;
    readonly failed: boolean;
    /** The person has denied notifications. */
    readonly blocked: boolean;
}

export function pushSwitch(): PushSwitch | undefined {
    return undefined;
}

export function turnPushOn(): Promise<void> {
    return Promise.resolve();
}

export function turnPushOff(): Promise<void> {
    return Promise.resolve();
}

export function visitPush(): Promise<void> {
    return Promise.resolve();
}

export function signOut(event: SubmitEvent): void {
    void event;
}
