"""What the tests read of the deal on either look: the skat, the cards each chair holds and the dealer's mark."""

from typing import TYPE_CHECKING

from tests.e2e.support import lampe, old_surface
from tests.e2e.support.looks import Family, Look, on_its_look

if TYPE_CHECKING:
    from playwright.sync_api import Locator

    from tests.e2e.support.looks import Scope


def skat_cards_of(scope: Scope) -> Locator:
    """The cards of the skat lying face down on the felt."""
    return on_its_look(scope, Family.DEAL, {Look.TODAY: old_surface.skat_cards, Look.LAMPE: lampe.skat_cards})(scope)


def count_tags_of(scope: Scope | Locator) -> Locator:
    """The number each other chair shows for the cards it holds, in a page or inside one chair."""
    return on_its_look(scope, Family.DEAL, {Look.TODAY: old_surface.count_tags, Look.LAMPE: lampe.count_tags})(scope)


def counter_word_of(scope: Scope) -> Locator:
    """What the table says while a hand is bid."""
    return on_its_look(scope, Family.DEAL, {Look.TODAY: old_surface.counter_word, Look.LAMPE: lampe.counter_word})(
        scope
    )


def dealer_marks_of(scope: Scope | Locator) -> Locator:
    """The marks that name the chair that gives, in a page or inside one chair."""
    return on_its_look(scope, Family.DEAL, {Look.TODAY: old_surface.dealer_marks, Look.LAMPE: lampe.dealer_marks})(
        scope
    )


def waits_marks_of(scope: Scope | Locator) -> Locator:
    """The marks that say a chair waits for the viewer, in a page or inside one chair."""
    return on_its_look(scope, Family.DEAL, {Look.TODAY: old_surface.waits_marks, Look.LAMPE: lampe.waits_marks})(scope)
