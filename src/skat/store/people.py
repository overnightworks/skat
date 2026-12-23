"""What Skat holds about a person, for webauth's people routes, which `WebAuth.install(..., people=)` mounts. The
routes answer nothing yet: every call fails, so each route answers a plain 500 and changes nothing.
"""

from typing import NoReturn

from webauth.ports import PersonHoldings


class SkatPersonHoldings(PersonHoldings):
    """Skat's `PersonHoldings`. An erasure fails in `stop_work`, before webauth ends a session and so before it would
    call `erase`.
    """

    def _unanswered(self, subject: str) -> NoReturn:
        # The message names no subject: it ends up in the log of the failed request.
        raise NotImplementedError("Skat answers nothing about a person yet")

    export = census = stop_work = erase = _unanswered
