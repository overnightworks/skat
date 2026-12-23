"""Webauth's fake issuer with Skat's domain: the settings it is built from, the MCP agent token, the grant hold."""

import json
import queue
import secrets
import threading
import time
from dataclasses import dataclass, field, replace
from functools import cache
from typing import TYPE_CHECKING

from agents.mcp_wire import MCP_ENDPOINT_PATH
from webauth.testing import FakeIssuer
from webauth.web_auth import IssuerCalls

from skat.web.sign_in import SignInConfigs, build_sign_in_configs
from tests.support.in_memory_stores import in_process_rate_limits
from tests.support.sign_in_settings import (
    ADMIN_GROUP,
    AGENT_GROUP,
    MCP_CLIENT_ID,
    MCP_GROUP,
    MCP_SCOPE,
    PEOPLE_CLIENT_ID,
    TEST_ISSUER,
    TEST_REALM,
)

if TYPE_CHECKING:
    from webauth.oidc import TokenRequest

    from skat.web.settings import ServerSettings
    from tests.support.sign_in_settings import SignInSettings

ACCESS_TOKEN_LIFETIME_SECONDS = 300
# The person behind a people call, who has no account in Skat.
PEOPLE_CALLER_SUBJECT = "platform-admin-subject"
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
        return IssuerCalls(
            post_token_request=self.post_token_request,
            fetch_key_set=self.fetch_key_set,
            fetch_provider_metadata=self.fetch_provider_metadata,
        )

    def discovery_document(self) -> dict[str, object]:
        return json.loads(self.fetch_provider_metadata(self._realm_issuer))

    def serving(self, **members: object) -> IssuerCalls:
        """The calls of this issuer, whose discovery document has the given members in place of its own."""
        served = json.dumps({**self.discovery_document(), **members}).encode()
        return replace(self.calls, fetch_provider_metadata=lambda _url: served)

    def discovered(self, member: str) -> str:
        """The address the discovery document names for `member`, as the sign-in must send a person or a form to it."""
        return str(self.discovery_document()[member])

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
        claims: dict[str, object] = {
            "sub": subject,
            "aud": self._resource_url,
            "azp": MCP_CLIENT_ID,
            "scope": MCP_SCOPE,
            "groups": [MCP_GROUP, AGENT_GROUP],
            "agent_owner": "the-agents-owner",
            "agent_name": "Mozart",
            **changes,
        }
        return self._access_token(claims)

    def people_token(self, **changes: object) -> str:
        """An RFC 9068 access token of the people client, held by an admin of Skat; changes work as in `agent_token`."""
        claims: dict[str, object] = {
            "sub": PEOPLE_CALLER_SUBJECT,
            "aud": TEST_REALM.client_id,
            "azp": PEOPLE_CLIENT_ID,
            "groups": [ADMIN_GROUP],
            **changes,
        }
        return self._access_token(claims)

    def _access_token(self, claims: dict[str, object]) -> str:
        issued_at = int(time.time())
        stamped = {"iss": self._realm_issuer, "iat": issued_at, "exp": issued_at + ACCESS_TOKEN_LIFETIME_SECONDS}
        present = {name: value for name, value in {**stamped, **claims}.items() if value is not None}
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


@cache
def _discovery_document(issuer: str) -> bytes:
    return FakeIssuer(issuer=issuer, client_id=TEST_REALM.client_id).fetch_provider_metadata(issuer)


def discovery_calls(issuer: str = TEST_ISSUER) -> IssuerCalls:
    """Calls whose discovery answers for the issuer at `issuer`, for a start that signs nobody in."""
    document = _discovery_document(issuer)
    return IssuerCalls(fetch_provider_metadata=lambda _url: document)


def configs_built_from(settings: ServerSettings) -> SignInConfigs:
    """The sign-in configs of the settings, discovered at a fake issuer that answers for their issuer."""
    return build_sign_in_configs(settings, in_process_rate_limits(), discovery_calls(settings.oidc_issuer))
