<script lang="ts">
    import { onMount, untrack } from "svelte";
    import type { Outcome, Table } from "../../routes/(start)/tables.ts";
    import { retryDelayMilliseconds } from "#lib/backoff.ts";
    import { browserCallHost, greetCall, type CallChannel } from "#lib/callFrame.ts";
    import {
        acceptedPlacements,
        holdOf,
        holesPath,
        occupancyBySeat,
        occupancyOf,
        openSeats,
        postedSeats,
        readPersonKeys,
        seatsMessage,
        shownAsInView,
        shownTable,
        type PostedSeat,
        type SeatKeys,
        type TileReading,
    } from "#lib/callSeats.ts";
    import { clipBackdrops, tileAt } from "./anchors.ts";
    import { call, endCall, greetedByCall, showThrough } from "./call.svelte.ts";

    // The framed table's side of the call: it greets the call, tells it where each chair's tile lies, takes its answer
    // `placed` and makes the chairs the call placed see-through: it tells the page's state which chairs are, and cuts the
    // windows out of the backdrops a look marks. It draws nothing itself; the rules are in callSeats.ts, the reads and the
    // clips in anchors.ts and the state in call.svelte.ts.
    // Who sits and which version the keys must match follow the newest table the stream brought, at once; the table the
    // page shows may lag behind it while an auction is told or a closing waits, and only the tiles are read from that.
    // The keys are read again for every version of that table, one request at a time. While the keys are older than the
    // table, nothing new is posted and a chair whose occupant is unchanged keeps its hole; a chair whose occupant changed
    // shuts at once, and one whose re-read key differs from the posted one shuts when the keys arrive.
    // While the page is greeted and visible, every animation frame reads the tiles, so a move without a resize is
    // caught; a posted payload and a written clip path are each posted or written only when they differ from the last.
    const {
        tableId,
        outcome,
        newest,
    }: {
        tableId: string;
        /** What the page shows: the table it has, or that none is there. */
        outcome: Outcome | null;
        /** The newest table the page has received, shown or not, or null while it has none. */
        newest: Table | null;
    } = $props();

    const table = $derived(shownTable(outcome));
    const missing = $derived(outcome?.kind === "missing");
    // The chairs of a live table; an ended table has none to tell, and the call hears that, as it does of a gone one.
    const view = $derived(newest !== null && newest.ended === null ? newest : null);
    const closed = $derived(missing || (newest !== null && view === null));
    const host = browserCallHost();
    let channel: CallChannel | null = null;
    let posted: readonly PostedSeat[] = [];
    let postedText = "";
    let placed: ReadonlySet<string> = new Set();
    let fullPostWanted = false;
    let frame: number | undefined;
    let keys: SeatKeys | null = null;
    let keysFailed = false;
    let failedReads = 0;
    // An object: what happens during a request is not narrowed away by the code that waits for it.
    const reads = { running: false, again: false, leaving: false };
    let retryTimer: ReturnType<typeof setTimeout> | undefined;

    function readTiles(chairs: Table["chairs"], read: SeatKeys): TileReading[] {
        return chairs.flatMap((facts) => {
            const key = read.keys.get(facts.seat);
            const tile = tileAt(facts.seat);
            return key === undefined || tile === undefined
                ? []
                : [{ seat: facts.seat, key, occupancy: occupancyOf(facts), ...tile }];
        });
    }

    function post(seats: readonly PostedSeat[]): void {
        const message = seatsMessage(tableId, seats);
        const text = JSON.stringify(message);
        if (!fullPostWanted && text === postedText) return;
        channel?.post(message);
        posted = seats;
        postedText = text;
        fullPostWanted = false;
    }

    function paintHoles(current: Table | null): void {
        const occupancyNow = occupancyBySeat(current?.chairs ?? []);
        const open = openSeats({ posted, placed, occupancyNow, keysNow: keys?.keys ?? new Map() });
        const holes = open.map(({ entry }) => entry);
        showThrough(new Set(open.map(({ seat }) => seat)));
        clipBackdrops((owner) => (holes.length === 0 ? "" : holesPath(owner, holes)));
    }

    // The boxes go out only while the keys are those of the view's version; a failed read or a table that ended or is
    // gone posts an empty list, and keys of an older version leave the call its last layout, whose holes stay open for each
    // chair that holds what it held when it was posted.
    function flush(): void {
        const hold = holdOf({ closed, failed: keysFailed, fits: keys !== null && keys.version === view?.version });
        if (hold === "closed" || hold === "failed") post([]);
        else if (hold === "current" && view !== null && table !== null && keys !== null) {
            const tiles = readTiles(table.chairs, keys);
            post(postedSeats(shownAsInView(tiles, occupancyBySeat(view.chairs))));
        }
        paintHoles(view);
    }

    function runFrames(): void {
        if (frame !== undefined || !call.greeted || document.visibilityState !== "visible") return;
        frame = requestAnimationFrame(() => {
            frame = undefined;
            flush();
            runFrames();
        });
    }

    async function readKeys(): Promise<void> {
        if (reads.running) {
            reads.again = true;
            return;
        }
        reads.running = true;
        clearTimeout(retryTimer);
        const read = await readPersonKeys(host.fetch.bind(host), tableId);
        reads.running = false;
        if (reads.leaving) return;
        if (read === null) {
            keysFailed = true;
            retryTimer = setTimeout(() => void readKeys(), retryDelayMilliseconds(failedReads));
            failedReads += 1;
        } else {
            keys = read;
            keysFailed = false;
            failedReads = 0;
        }
        if (reads.again) {
            reads.again = false;
            void readKeys();
        }
    }

    function hello(first: boolean): void {
        placed = new Set();
        fullPostWanted = true;
        if (first) greetedByCall();
        runFrames();
    }

    function seeWhetherVisible(): void {
        if (document.visibilityState === "visible") {
            fullPostWanted = true;
            runFrames();
        } else if (frame !== undefined) {
            cancelAnimationFrame(frame);
            frame = undefined;
        }
    }

    onMount(() => {
        channel = greetCall(
            untrack(() => tableId),
            host,
            {
                onHello: hello,
                onPlaced: (placedKeys) => {
                    placed = acceptedPlacements(placedKeys, posted);
                },
            },
        );
        document.addEventListener("visibilitychange", seeWhetherVisible);
        return () => {
            reads.leaving = true;
            channel?.stop();
            document.removeEventListener("visibilitychange", seeWhetherVisible);
            if (frame !== undefined) cancelAnimationFrame(frame);
            clearTimeout(retryTimer);
            endCall();
        };
    });

    // Every new version of the view asks for the keys of the newest, so a read that ends older than the view runs again;
    // one request runs at a time. Meanwhile nothing new is posted, a chair whose occupant is unchanged keeps its hole, and
    // a chair whose re-read key is not the posted one shuts when the read lands.
    const version = $derived(view?.version ?? null);
    $effect(() => {
        if (call.greeted && version !== null) untrack(() => void readKeys());
    });
</script>
