from typing import TYPE_CHECKING

from sqlalchemy import func, select

from skat.store.schema import sessions
from tests.e2e.support.browser import subject_of

if TYPE_CHECKING:
    from tests.e2e.support.server import RunningServer


def holds_a_session(server: RunningServer, username: str) -> bool:
    """Whether the database holds a session of the person who signed in as `username`."""
    with server.engine.connect() as connection:
        held = connection.execute(
            select(func.count()).select_from(sessions).where(sessions.c.account_id == subject_of(username))
        ).scalar_one()
    return held > 0


def end_sessions_of(server: RunningServer, username: str) -> None:
    """Ends every session of the person who signed in as `username`, keeping the account as a sign-out would."""
    with server.stores.session_transaction() as sessions:
        ended = sessions.delete_for_user(subject_of(username))
    assert ended, f"{username} has no session to end"


def end_session(server: RunningServer, session_id: str) -> None:
    """Ends the one session, as the person's sign-out on that browser would."""
    with server.stores.session_transaction() as sessions:
        sessions.delete(session_id)


def session_is_stored(server: RunningServer, session_id: str) -> bool:
    with server.stores.session_transaction() as sessions:
        return sessions.load(session_id) is not None
