import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from http import HTTPStatus
from typing import TYPE_CHECKING, Annotated, Protocol
from urllib.parse import parse_qs, quote, urlsplit

import structlog
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
from logline import StepTimer
from webauth.config import SessionLifetime, WebAuthConfig, WebAuthSettingError
from webauth.oidc import OidcClientConfig, ProviderMetadataFetch, TokenRequestPost, discover_oidc_client_config
from webauth.policies import CsrfPolicy
from webauth.ports import AuditSink
from webauth.proxies import TrustedProxies
from webauth.sign_in_routes import LogoutPageText
from webauth.web_auth import IssuerCalls, OidcSignIn, WebAuth, WebAuthSettings, WebAuthStores
from webauth.web_auth import SignInPages as WebAuthSignInPages

from skat.web.constants import (
    AUTH_CALLBACK_PATH,
    AUTH_START_PATH,
    CALL_MODE,
    CALL_SIGN_IN_PATH,
    LOGIN_PATH,
    MODE_QUERY_NAME,
    NO_ACCESS_PATH,
    OIDC_LEEWAY_SECONDS,
    OIDC_SCOPES,
    RETURN_PATH_QUERY_NAME,
    SESSION_LIFETIME_SECONDS,
)
from skat.web.gate import admission_for, taking_people_tokens
from skat.web.languages import APP_LANGUAGES, language_of_request
from skat.web.mcp import Exclusion, excluded
from skat.web.routes import READ_METHODS
from skat.web.secret_files import StartRefusedError, read_secret_file
from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import text

if TYPE_CHECKING:
    from collections.abc import Generator
    from datetime import datetime

    from fastapi import FastAPI
    from pydantic import SecretStr
    from starlette.requests import HTTPConnection
    from webauth.admission import GroupPath
    from webauth.jwt_verification import KeySetFetch
    from webauth.middleware import BearerGate, SessionGate
    from webauth.oidc import TokenEndpointAnswer, TokenRequest
    from webauth.page_shell import BuiltSignInPages
    from webauth.policies import RateLimitPolicy, SecurityHeadersPolicy
    from webauth.ports import (
        AccountEvent,
        PersonHoldings,
        RateLimitBackend,
        SessionTransaction,
        SignInTransaction,
        WallClock,
    )

    from skat.web.routes import BuiltPages
    from skat.web.settings import ServerSettings

FETCH_DESTINATION_HEADER = "Sec-Fetch-Dest"
DOCUMENT_DESTINATION = "document"

logger = structlog.get_logger()
_STEP_LOGGER = logging.getLogger(__name__)


class LoggingAuditSink(AuditSink):
    """Logs each account event by its kind, the issuer's subject and the role, never a username."""

    def account_event(self, event: AccountEvent) -> None:
        logger.info("account.changed", kind=event.kind.value, sub=event.subject_id, role=event.role)


class SignInPorts(Protocol):
    """What the app signs in with: the transaction the gate and the streams read a session in, the sign-in entry and
    the sweep of expired sessions, all over the database every pod shares.
    """

    @property
    def session_transaction(self) -> SessionTransaction: ...

    @property
    def transaction(self) -> SignInTransaction: ...

    def delete_expired(self, now: datetime) -> int: ...


class SignInConfigurationError(StartRefusedError):
    """The sign-in settings cannot start Skat; the message names settings, never their values."""


@dataclass(frozen=True)
class SignInConfigs:
    oidc_client: OidcClientConfig
    web_auth: WebAuthConfig
    trusted_proxies: TrustedProxies
    login_group: GroupPath
    admin_group: GroupPath | None


class IssuerRefusal(StrEnum):
    """Why a call to the issuer ended refused: the one set of `reason`s of its log lines."""

    ERROR_STATUS = "error_status"


ISSUER_OVER_HTTPS = IssuerCalls()

SETTING_OF_REFUSED_FIELD = {
    "issuer": "oidc_issuer",
    "redirect_uri": "public_origin",
    "post_logout_redirect_uri": "public_origin",
    "allowed_hosts_exact": "public_origin",
    "session_secret": "session_secret_file",
    "admin_group": "REALM_ADMIN_GROUP",
    "oidc.groups.login_group": "REALM_LOGIN_GROUP",
}


def build_sign_in_configs(
    settings: ServerSettings,
    rate_limits: RateLimitBackend,
    issuer_calls: IssuerCalls,
    wall_clock: WallClock = time.time,
) -> SignInConfigs:
    if settings.realm.people_client_id is not None and settings.realm.admin_group is None:
        raise SignInConfigurationError("REALM_ADMIN_GROUP is refused: REALM_PEOPLE_CLIENT_ID is set and needs it")
    client_secret = read_secret_file(settings.oidc_client_secret_file, "oidc_client_secret_file")
    session_secret = read_secret_file(settings.session_secret_file, "session_secret_file")
    with _refusals_naming_settings(OidcClientConfig.__name__):
        oidc_client = _discover_oidc_client(settings, client_secret, issuer_calls.fetch_provider_metadata)
    trusted_proxies = _parse_trusted_proxies(settings.trusted_proxies)
    with _refusals_naming_settings(WebAuthConfig.__name__):
        web_auth = _build_web_auth_config(settings, session_secret, rate_limits, wall_clock)
    return SignInConfigs(
        oidc_client=oidc_client,
        web_auth=web_auth,
        trusted_proxies=trusted_proxies,
        login_group=settings.realm.login_group,
        admin_group=settings.realm.admin_group,
    )


def setting_refusal(call: str, refusal: WebAuthSettingError) -> SignInConfigurationError:
    """Names the Skat setting webauth's refused field comes from, or the call when no setting owns the field."""
    setting = SETTING_OF_REFUSED_FIELD.get(refusal.field, call)
    return SignInConfigurationError(f"{setting} is refused: {refusal}")


@contextmanager
def _refusals_naming_settings(call: str) -> Generator[None]:
    """Turns a setting webauth refuses inside the block into Skat's refusal to start, naming Skat's setting."""
    try:
        yield
    except WebAuthSettingError as refusal:
        raise setting_refusal(call, refusal) from None


def _parse_trusted_proxies(raw: str) -> TrustedProxies:
    try:
        return TrustedProxies.parse(raw)
    except ValueError:
        raise SignInConfigurationError("trusted_proxies is refused: name addresses or CIDR blocks") from None


def _discover_oidc_client(
    settings: ServerSettings, client_secret: SecretStr, fetch_provider_metadata: ProviderMetadataFetch
) -> OidcClientConfig:
    return discover_oidc_client_config(
        settings.oidc_issuer,
        fetch_provider_metadata=fetch_provider_metadata,
        client_id=settings.realm.client_id,
        client_secret=client_secret,
        redirect_uri=settings.public_origin + AUTH_CALLBACK_PATH,
        post_logout_redirect_uri=settings.public_origin + LOGIN_PATH,
        scopes=OIDC_SCOPES,
        leeway_seconds=OIDC_LEEWAY_SECONDS,
    )


def _build_web_auth_config(
    settings: ServerSettings, session_secret: SecretStr, rate_limits: RateLimitBackend, wall_clock: WallClock
) -> WebAuthConfig:
    return WebAuthConfig(
        session_secret=session_secret,
        rate_limits=rate_limits,
        allowed_hosts_exact=frozenset({urlsplit(settings.public_origin).netloc}),
        session_lifetime=SessionLifetime(
            idle_seconds=SESSION_LIFETIME_SECONDS, absolute_max_age_seconds=SESSION_LIFETIME_SECONDS
        ),
        cookie_samesite="lax",
        cookie_secure=True,
        wall_clock=wall_clock,
    )


def _timed_token_request(post: TokenRequestPost) -> TokenRequestPost:
    """The call, with each exchange written as one log line; an issuer that answers an error status refused it."""

    def timed(request: TokenRequest) -> TokenEndpointAnswer:
        with StepTimer("token_exchange.ended", _STEP_LOGGER) as step:
            answer = post(request)
            step.add(status=answer.status)
            if answer.status >= HTTPStatus.BAD_REQUEST:
                step.refuse(IssuerRefusal.ERROR_STATUS)
        return answer

    return timed


def _timed_key_set_fetch(fetch: KeySetFetch) -> KeySetFetch:
    """The fetch, with each call written as one log line."""

    def timed(url: str) -> bytes:
        with StepTimer("key_set_fetch.ended", _STEP_LOGGER):
            return fetch(url)

    return timed


def timed_issuer_calls(calls: IssuerCalls) -> IssuerCalls:
    """The two calls to the issuer, each written as one log line."""
    return replace(
        calls,
        post_token_request=_timed_token_request(calls.post_token_request),
        fetch_key_set=_timed_key_set_fetch(calls.fetch_key_set),
    )


def build_web_auth(
    configs: SignInConfigs,
    issuer_calls: IssuerCalls,
    stores: SignInPorts,
    sign_in_pages: BuiltSignInPages,
    *,
    security_headers: SecurityHeadersPolicy,
    rate_limit: RateLimitPolicy | None = None,
    gate: SessionGate | None = None,
) -> WebAuth:
    """The auth of the app, built before its routes: webauth serves the start, callback, logout, back-channel and
    session check routes at its default paths and the gates, and the pages stay Skat's.
    """
    with _refusals_naming_settings(WebAuth.__name__):
        return WebAuth.build(
            WebAuthSettings(
                config=configs.web_auth,
                max_sessions=None,
                security_headers=security_headers,
                csrf_origin=CsrfPolicy(),
                rate_limit=rate_limit,
                languages=APP_LANGUAGES,
            ),
            oidc=OidcSignIn(
                client=configs.oidc_client,
                keeps_id_token=True,
                groups=admission_for(configs.oidc_client.issuer, configs.login_group, configs.admin_group),
                pages=_web_auth_pages(sign_in_pages),
                issuer_calls=timed_issuer_calls(issuer_calls),
            ),
            stores=WebAuthStores(sign_in=stores.transaction, sessions=stores.session_transaction),
            front=configs.trusted_proxies,
            gate=gate,
        )


def install_web_auth(
    auth: WebAuth, app: FastAPI, *, bearer: BearerGate, people_client_id: str | None, holdings: PersonHoldings
) -> None:
    """Installs `auth` after the app's last route. With a people client, `bearer` also takes that client's token on the
    people routes, which answer from `holdings`; without one the routes do not exist.
    """
    people = None
    if people_client_id is not None:
        bearer, people = taking_people_tokens(bearer, people_client_id), holdings
    with _refusals_naming_settings(WebAuth.__name__):
        auth.install(app, bearer=bearer, people=people)


def _web_auth_pages(sign_in_pages: BuiltSignInPages) -> WebAuthSignInPages:
    return WebAuthSignInPages(
        refused=sign_in_pages.refused, logout_page_text=logout_page_text, ui_language=language_of_request
    )


def logout_page_text(request: HTTPConnection) -> LogoutPageText:
    language = language_of_request(request)
    return LogoutPageText(language=language, button_label=text(language, "logout.button"))


def create_pages_router(pages: BuiltPages) -> APIRouter:
    """The signed-out, framed call sign-in and no-access pages, and where a page without a session goes."""
    router = APIRouter()

    @router.api_route(LOGIN_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def signed_out(
        request: Request, next_path: Annotated[str | None, Query(alias=RETURN_PATH_QUERY_NAME)] = None
    ) -> Response:
        """Sends a page asked for without a session straight to the start route with the raw `next`; webauth is the
        only validator of it. Only a framed call-mode table lands on the call sign-in page: the issuer refuses a
        frame, and any `Sec-Fetch-Dest` but an explicit `document` counts as one, so a frame is never left blank."""
        if next_path is None:
            return pages.sign_in.signed_out(request)
        # `+` with the encoded value on its right is the concatenation CodeQL's py/url-redirection accepts
        # as a fixed local target; an f-string is not.
        is_call_mode = _is_call_mode_table(next_path)
        in_frame = is_call_mode and request.headers.get(FETCH_DESTINATION_HEADER) != DOCUMENT_DESTINATION
        target = CALL_SIGN_IN_PATH if in_frame else AUTH_START_PATH
        response = RedirectResponse(
            target + "?" + RETURN_PATH_QUERY_NAME + "=" + quote(next_path, safe=""), HTTPStatus.SEE_OTHER
        )
        if is_call_mode:
            response.headers["Vary"] = FETCH_DESTINATION_HEADER
        return response

    @router.api_route(CALL_SIGN_IN_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def call_sign_in(request: Request) -> Response:
        return pages.framed.page(request)

    @router.api_route(NO_ACCESS_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def no_access(request: Request) -> Response:
        return pages.sign_in.no_access(request)

    return router


def _is_call_mode_table(next_path: str) -> bool:
    """Only chooses the page; webauth alone validates where a sign-in lands."""
    try:
        address = urlsplit(next_path)
    except ValueError:
        return False
    return (
        not address.scheme
        and not address.netloc
        and address.path.startswith(TABLE_PAGE_PREFIX)
        and CALL_MODE in parse_qs(address.query).get(MODE_QUERY_NAME, [])
    )
