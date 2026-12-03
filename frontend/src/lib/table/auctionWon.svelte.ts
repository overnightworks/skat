export const WON_MOMENT_MILLISECONDS = 2500;

/** Whether this page saw the auction end a moment ago: the first moment of the declaring, which only a page that watched it shows. */
export const auctionWon = $state<{ now: boolean }>({ now: false });

let timer: ReturnType<typeof setTimeout> | undefined;

/** The auction ended while the page watched: the moment stands for a short while and goes by itself. */
export function auctionEnded(): void {
    auctionWon.now = true;
    clearTimeout(timer);
    timer = setTimeout(() => (auctionWon.now = false), WON_MOMENT_MILLISECONDS);
}

/** Nothing of an auction's end was seen, as on a table the page has just opened or left. */
export function resetAuctionWon(): void {
    auctionWon.now = false;
    clearTimeout(timer);
}
