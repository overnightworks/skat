import secrets
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import SecretStr
from webauth.admission import AppRole
from webauth.ports import AccountKind
from webauth.testing import signed_in_session

from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN

if TYPE_CHECKING:
    from webauth.config import WebAuthConfig
    from webauth.ports import AccountTheme, UserRecord
    from webauth.testing import SignedInSession

    from skat.web.sign_in import SignInPorts

SUBJECT_BYTES = 12


@dataclass(frozen=True)
class SignedInMember:
    """A member's account and a session webauth's test kit opened for it."""

    account: UserRecord
    session: SignedInSession


def handshake_headers(member: SignedInMember | None, origin: str | None = TEST_PUBLIC_ORIGIN) -> dict[str, str]:
    """The headers of a socket handshake: the origin, and the member's cookies when there is one."""
    headers = {} if origin is None else {"origin": origin}
    if member is not None:
        headers["cookie"] = member.session.cookie_header
    return headers


def new_account(stores: SignInPorts) -> UserRecord:
    """A member's account under a fresh subject."""
    suffix = secrets.token_hex(SUBJECT_BYTES)
    with stores.transaction() as entry:
        return entry.accounts.create_for_subject(
            f"subject-{suffix}", f"member-{suffix}", role=AppRole.USER, kind=AccountKind.PERSON
        )


def account_of(stores: SignInPorts, subject: str) -> UserRecord | None:
    """The account under the issuer's `subject`, if it signed in."""
    with stores.transaction() as entry:
        return entry.accounts.get(subject)


def signed_in_member(
    stores: SignInPorts,
    config: WebAuthConfig,
    *,
    account: UserRecord | None = None,
    refresh_token: str | None = None,
    account_language: str | None = None,
    account_theme: AccountTheme | None = None,
) -> SignedInMember:
    """A session opened as sign-in opens one at `config`'s clock.

    Without `account` the member is a fresh account; with it, the session is a further device of that account.
    Without `refresh_token` the session holds none, as one opened before Skat kept them. `account_language` is the
    locale the issuer gave at sign-in, `account_theme` the choice of light or dark; without one the session holds none.
    """
    if account is None:
        account = new_account(stores)
    session = signed_in_session(
        stores.transaction,
        config,
        account.id,
        refresh_token=None if refresh_token is None else SecretStr(refresh_token),
        account_language=account_language,
        account_theme=account_theme,
    )
    return SignedInMember(account=account, session=session)
