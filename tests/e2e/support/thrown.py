"""What a page shows of a throw: the sentence it says aloud and the throw it draws on the felt.

Each reader keeps one name and signature for every look: it hands the page and the readers of the region, one per look
that draws it, to `looks.on_its_look`.
"""

from typing import TYPE_CHECKING

from tests.e2e.support import page_states
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from playwright.sync_api import Locator

    from tests.e2e.support.looks import Scope

# Today's surface says a throw in a live region of its own, whose whole text is the sentence; lampe's one announcement
# joins its sentences, so the throw's is read by containment.
_TOLD = {
    Look.TODAY: lambda scope, sentence: scope.get_by_text(sentence, exact=True),
    Look.LAMPE: page_states.said,
}
# The thrown thing as each look draws it: today's flying emote, and lampe's drawing on the felt.
_DRAWN = {Look.TODAY: ".thrown .emote", Look.LAMPE: ".thrown-layer .thrown"}
# Whether anything plays on a drawn throw.
FLIES = "(drawn) => drawn.getAnimations().length > 0"


def told(scope: Scope, sentence: str) -> Locator:
    """The places where the page says the throw's `sentence` aloud."""
    return on_its_look(scope, Family.THROWN, _TOLD)(scope, sentence)


def drawn_throws(scope: Scope) -> Locator:
    """The throws the page draws on its felt now."""
    return scope.locator(on_its_look(scope, Family.THROWN, _DRAWN))
