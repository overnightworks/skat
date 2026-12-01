// The first tap arms the key for this long; only a second tap inside the time confirms.
export const ARMED_MILLISECONDS = 3000;

/** The rule of a key that asks a second tap: the first tap arms it, the second confirms, and the time or a press elsewhere disarms it. */
export class TwoTap {
    armed = $state(false);
    readonly #confirm: () => void;
    readonly #arms: () => boolean;
    #timer: ReturnType<typeof setTimeout> | undefined;

    /** `arms` is asked at every tap: a key that does not arm confirms on its first tap. */
    constructor(confirm: () => void, arms: () => boolean) {
        this.#confirm = confirm;
        this.#arms = arms;
    }

    tap(): void {
        clearTimeout(this.#timer);
        if (this.#arms() && !this.armed) {
            this.armed = true;
            this.#timer = setTimeout(() => {
                this.disarm();
            }, ARMED_MILLISECONDS);
        } else {
            this.disarm();
            this.#confirm();
        }
    }

    disarm(): void {
        clearTimeout(this.#timer);
        this.armed = false;
    }
}
