from skat.table.records import (
    Actor,
    TableRecord,
)
from tests.support.played_game import an_entry
from tests.support.seated_tables import a_table, chairs_of

ANNA = Actor(account_id="account-anna", display_name="Anna")
BEN = Actor(account_id="account-ben", display_name="Ben")
CLEO = Actor(account_id="account-cleo", display_name="Cleo")
DORA = Actor(account_id="account-dora", display_name="Dora")
TABLE_VERSION = 9


def pending(*ready_seats: int, games: int = 2) -> TableRecord:
    """Three seated after their `games`-th game: no hand, no steps, the dealer and the list; `ready_seats` tapped."""
    return a_table(
        version=TABLE_VERSION,
        chairs=chairs_of((1, ANNA), (2, BEN), (3, CLEO), ready_seats=ready_seats),
        dealer=2,
        game_list=tuple(an_entry() for _ in range(games)),
    )
