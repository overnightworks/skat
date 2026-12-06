"""The list of who said yes to agents as platform serves it, which a test changes while the app runs."""

from datetime import datetime, timedelta

from agents.sharing import SharingList

from tests.support.sign_in_settings import TEST_ISSUER
from tests.web.support.skat import FAKE_EPOCH


class ServedList:
    """What the app reads as the list, as a callable: the people who said yes, now, in a list valid until
    `valid_until`; `lapse` leaves it without a valid list, which the app reads as unknown.
    """

    def __init__(self, *yes: str, valid_until: datetime = FAKE_EPOCH + timedelta(days=1)) -> None:
        self.yes = set(yes)
        self.valid_until = valid_until
        self.lapsed = False

    def __call__(self) -> SharingList | None:
        if self.lapsed:
            return None
        return SharingList(
            version=1,
            issuer=TEST_ISSUER,
            valid_until=self.valid_until,
            agents=frozenset(self.yes),
            public=frozenset(),
            agent_accounts=frozenset(),
        )

    def lapse(self) -> None:
        self.lapsed = True
