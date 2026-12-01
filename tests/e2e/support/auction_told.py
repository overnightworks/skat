import json
from typing import TYPE_CHECKING, Any

from tests.e2e.support import lampe, old_surface
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from playwright.sync_api import Page

# Keeps on window.auctionShown what the page shows of its auction each time that changes, from now on, as the surface's
# reader gives it. Beside each entry window.auctionHeard keeps how many recordings the page's voice had started by
# then.
WATCHING_THE_AUCTION = """() => {
    const shown = AUCTION_AS_SHOWN;
    window.auctionShown = [shown()];
    window.auctionHeard = [window.recordingsStarted.length];
    new MutationObserver(() => {
        const now = shown();
        if (now === window.auctionShown.at(-1)) return;
        window.auctionShown.push(now);
        window.auctionHeard.push(window.recordingsStarted.length);
    }).observe(document.querySelector(STAGE), {
        subtree: true, childList: true, characterData: true, attributes: true,
    });
}"""


def watching_the_auction(auction_as_shown: str, stage: str) -> str:
    return WATCHING_THE_AUCTION.replace("AUCTION_AS_SHOWN", auction_as_shown).replace("STAGE", json.dumps(stage))


def watch_the_auction(page: Page) -> None:
    """Keeps what `page` shows of its auction from now on, each time it changes."""
    watching = {
        Look.TODAY: watching_the_auction(old_surface.AUCTION_AS_SHOWN, old_surface.STAGE),
        Look.LAMPE: watching_the_auction(lampe.AUCTION_AS_SHOWN, lampe.STAGE),
    }
    page.evaluate(on_its_look(page, Family.AUCTION, watching))


def auction_shown(page: Page) -> list[dict[str, Any]]:
    """What `page` showed of its auction since it was watched, one entry per change, in order."""
    return page.evaluate("window.auctionShown.map((shown) => JSON.parse(shown))")


def words_heard(page: Page) -> list[int]:
    """How many recordings the voice of `page` had started at each entry of what the page showed."""
    return page.evaluate("window.auctionHeard")


def shown(counter: str, chairs: dict[int, tuple[str | None, bool]]) -> dict[str, Any]:
    """One entry of what a page shows: the counter's digits and, by seat, the chair's word and whether it is out."""
    return {
        "counter": counter,
        "chairs": {str(seat): {"says": says, "out": out} for seat, (says, out) in chairs.items()},
    }
