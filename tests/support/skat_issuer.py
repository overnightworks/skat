"""Webauth's fake issuer with Skat's domain: the settings it is built from, the MCP agent token, the grant hold."""

import queue
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from agents.mcp_wire import MCP_ENDPOINT_PATH
from webauth.web_auth import IssuerCalls
from webauth_testing import FakeIssuer

from tests.support.sign_in_settings import AGENT_GROUP, MCP_CLIENT_ID, MCP_GROUP, MCP_SCOPE

if TYPE_CHECKING:
    from webauth.oidc import TokenRequest

    from tests.support.sign_in_settings import SignInSettings

AGENT_TOKEN_LIFETIME_SECONDS = 300
REFRESH_TOKEN_BYTES = 32
GRANT_HOLD_CAP_SECONDS = 10


@dataclass(frozen=True)
class GrantHold:
    """Parks every grant of one type: `arrivals` holds one entry for each grant that arrived, and `release` lets them
    all go on."""

    arrivals: queue.SimpleQueue[None] = field(default_factory=queue.SimpleQueue)
    release: threading.Event = field(default_factory=threading.Event)


class SkatIssuer(FakeIssuer):
    """The issuer of Skat's tests: realm and client secret from the sign-in settings, refresh tokens single-use."""

    def __init__(self, sign_in: SignInSettings) -> None:
        self._realm_issuer = sign_in.settings.oidc_issuer
        super().__init__(
            issuer=self._realm_issuer,
            client_id=sign_in.settings.realm.client_id,
            client_secret=sign_in.client_secret,
        )
        self._resource_url = f"{sign_in.settings.public_origin}{MCP_ENDPOINT_PATH}"
        self._holds: dict[str, GrantHold] = {}
        self.revoke_refresh_tokens = True
        self.before_exchange = self._park_held_grant

    @property
    def calls(self) -> IssuerCalls:
        return IssuerCalls(post_token_request=self.post_token_request, fetch_key_set=self.fetch_key_set)

    @staticmethod
    def sign_in_claims(username: str, groups: list[str] | str | None) -> dict[str, object]:
        """The claims of a person who signs in; groups of None leave the claim out."""
        claims: dict[str, object] = {"preferred_username": username}
        if groups is not None:
            claims["groups"] = groups
        return claims

    def agent_token(self, subject: str, **changes: object) -> str:
        """An RFC 9068 access token for Skat's MCP resource that an agent of the fleet's client holds.

        A change replaces the claim of its name, and a change of None leaves the claim out.
        """
        issued_at = int(time.time())
        claims: dict[str, object] = {
            "iss": self._realm_issuer,
            "sub": subject,
            "aud": self._resource_url,
            "iat": issued_at,
            "exp": issued_at + AGENT_TOKEN_LIFETIME_SECONDS,
            "azp": MCP_CLIENT_ID,
            "scope": MCP_SCOPE,
            "groups": [MCP_GROUP, AGENT_GROUP],
            "agent_owner": "the-agents-owner",
            "agent_name": "Mozart",
            **changes,
        }
        present = {name: value for name, value in claims.items() if value is not None}
        return self.sign(present, header={"typ": "at+jwt"})

    def refresh_token_for(self, subject: str) -> str:
        """A refresh token the issuer honours for the subject's next grant."""
        refresh_token = secrets.token_urlsafe(REFRESH_TOKEN_BYTES)
        self.refresh_tokens[refresh_token] = subject
        return refresh_token

    def hold(self, grant_type: str) -> GrantHold:
        """Park every later grant of this type until the hold is released."""
        hold = GrantHold()
        self._holds[grant_type] = hold
        return hold

    def _park_held_grant(self, request: TokenRequest) -> None:
        grant_type = request.form["grant_type"]
        hold = self._holds.get(grant_type)
        if hold is None:
            return
        hold.arrivals.put(None)
        assert hold.release.wait(GRANT_HOLD_CAP_SECONDS), f"a held {grant_type} grant was never released"
