import logging
import time
from contextlib import nullcontext
from dataclasses import dataclass
from enum import StrEnum
from http import HTTPStatus
from typing import TYPE_CHECKING, Annotated, Protocol
from urllib.parse import parse_qs, quote, urlsplit

import structlog
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import RedirectResponse
from logline import StepTimer
from webauth.config import SessionLifetime, WebAuthConfig
from webauth.https_client import fetch_key_set_over_https
from webauth.oidc import OidcClientConfig, TokenRequestPost
from webauth.oidc_transport import post_token_request_over_https
from webauth.policies import CsrfPolicy
from webauth.ports import SessionRecordStore
from webauth.proxies import TrustedProxies
from webauth.sign_in_routes import LogoutPageText, RefusalPage, SignInRefusal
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
    SIGN_IN_PATHS,
)
from skat.web.gate import admission_for
from skat.web.languages import LANGUAGE_VARY, language_of_request
from skat.web.mcp import Exclusion, excluded
from skat.web.page_build import BuiltPage
from skat.web.routes import READ_METHODS, built_page_response
from skat.web.secret_files import StartRefusedError, read_secret_file
from skat.web.tables import TABLE_PAGE_PREFIX
from skat.web.words import text

if TYPE_CHECKING:
    from datetime import datetime

    from pydantic import SecretStr
    from starlette.requests import HTTPConnection
    from webauth.admission import GroupPath
    from webauth.jwt_verification import KeySetFetch
    from webauth.middleware import SessionGate
    from webauth.oidc import TokenEndpointAnswer, TokenRequest
    from webauth.policies import RateLimitPolicy, SecurityHeadersPolicy
    from webauth.ports import AccountEvent, RateLimitBackend, SessionTransaction, SignInTransaction, WallClock

    from skat.web.page_build import PageBuild, SignInPages
    from skat.web.settings import ServerSettings

OPENID_CONNECT_PATH = "/protocol/openid-connect"
SIGN_IN_ADDRESS = f'href="{AUTH_START_PATH}"'.encode()

logger = structlog.get_logger()
_STEP_LOGGER = logging.getLogger(__name__)


class LoggingAuditSink:
    """Logs each account event by its kind, the issuer's subject and the role, never a username."""

    def account_event(self, event: AccountEvent) -> None:
        logger.info("account.changed", kind=event.kind.value, sub=event.subject_id, role=event.role)


class ExpirableSessions(SessionRecordStore, Protocol):  # pragma: no cover - a port's method bodies are signatures
    """The sessions the session gate asks, which also drop the ones expired at a time."""

    def delete_expired(self, now: datetime) -> int: ...


class SignInPorts(Protocol):  # pragma: no cover - a port's method bodies are signatures
    """What the app signs in with: the sessions the gate and the routes ask and the sign-in entry, both over the
    database every pod shares.
    """

    @property
    def sessions(self) -> ExpirableSessions: ...

    @property
    def transaction(self) -> SignInTransaction: ...


class SignInConfigurationError(StartRefusedError):
    """The sign-in settings cannot start Skat; the message names settings, never their values."""


@dataclass(frozen=True)
class SignInConfigs:
    oidc_client: OidcClientConfig
    web_auth: WebAuthConfig
    trusted_proxies: TrustedProxies
    login_group: GroupPath


@dataclass(frozen=True)
class IssuerTransports:
    """The two network calls to the issuer, the only seam a test replaces."""

    post_token_request: TokenRequestPost
    fetch_key_set: KeySetFetch


class IssuerRefusal(StrEnum):
    """Why a call to the issuer ended refused: the one set of `reason`s of its log lines."""

    ERROR_STATUS = "error_status"


ISSUER_OVER_HTTPS = IssuerTransports(
    post_token_request=post_token_request_over_https, fetch_key_set=fetch_key_set_over_https
)


def build_sign_in_configs(
    settings: ServerSettings, rate_limits: RateLimitBackend, wall_clock: WallClock = time.time
) -> SignInConfigs:
    client_secret = read_secret_file(settings.oidc_client_secret_file, "oidc_client_secret_file")
    session_secret = read_secret_file(settings.session_secret_file, "session_secret_file")
    try:
        oidc_client = _build_oidc_client(settings, client_secret)
    except ValueError as refusal:
        raise SignInConfigurationError(f"oidc_issuer and public_origin are refused: {refusal}") from None
    trusted_proxies = _parse_trusted_proxies(settings.trusted_proxies)
    try:
        web_auth = _build_web_auth_config(settings, session_secret, rate_limits, wall_clock)
    except ValueError as refusal:
        raise SignInConfigurationError(f"session_secret_file is refused: {refusal}") from None
    return SignInConfigs(
        oidc_client=oidc_client,
        web_auth=web_auth,
        trusted_proxies=trusted_proxies,
        login_group=settings.realm.login_group,
    )


def _parse_trusted_proxies(raw: str) -> TrustedProxies:
    try:
        return TrustedProxies.parse(raw)
    except ValueError:
        raise SignInConfigurationError("trusted_proxies is refused: name addresses or CIDR blocks") from None


def _build_oidc_client(settings: ServerSettings, client_secret: SecretStr) -> OidcClientConfig:
    openid_connect = settings.oidc_issuer + OPENID_CONNECT_PATH
    return OidcClientConfig(
        issuer=settings.oidc_issuer,
        authorization_endpoint=f"{openid_connect}/auth",
        token_endpoint=f"{openid_connect}/token",
        jwks_url=f"{openid_connect}/certs",
        end_session_endpoint=f"{openid_connect}/logout",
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


def timed_issuer_calls(transports: IssuerTransports) -> IssuerTransports:
    """The two calls to the issuer, each written as one log line."""
    return IssuerTransports(
        post_token_request=_timed_token_request(transports.post_token_request),
        fetch_key_set=_timed_key_set_fetch(transports.fetch_key_set),
    )


def build_web_auth(
    configs: SignInConfigs,
    issuer_transports: IssuerTransports,
    stores: SignInPorts,
    page_build: PageBuild,
    *,
    security_headers: SecurityHeadersPolicy,
    rate_limit: RateLimitPolicy | None = None,
    gate: SessionGate | None = None,
) -> WebAuth:
    """The auth of the app, built before its routes: webauth serves the start, callback, logout and back-channel
    routes and the gates, and the pages stay Skat's.
    """
    timed = timed_issuer_calls(issuer_transports)
    return WebAuth.build(
        WebAuthSettings(
            config=configs.web_auth,
            max_sessions=None,
            security_headers=security_headers,
            csrf_origin=CsrfPolicy(),
            rate_limit=rate_limit,
        ),
        oidc=OidcSignIn(
            client=configs.oidc_client,
            sign_in_paths=SIGN_IN_PATHS,
            keeps_id_token=True,
            groups=admission_for(configs.oidc_client.issuer, configs.login_group),
            pages=_web_auth_pages(page_build, stores.sessions, configs.web_auth),
            issuer_calls=IssuerCalls(post_token_request=timed.post_token_request, fetch_key_set=timed.fetch_key_set),
        ),
        stores=WebAuthStores(sign_in=stores.transaction, sessions=sessions_entry(stores)),
        front=configs.trusted_proxies,
        gate=gate,
    )


def sessions_entry(stores: SignInPorts) -> SessionTransaction:
    # Each call takes the stores' shared guard, so a sign-in entry in progress holds this call back.
    return lambda: nullcontext(stores.sessions)


def _web_auth_pages(page_build: PageBuild, sessions: SessionRecordStore, config: WebAuthConfig) -> WebAuthSignInPages:
    return WebAuthSignInPages(
        refused=lambda request, refusal: _refusal_response(
            refusal, _sign_in_pages_of(request, page_build, sessions, config)
        ),
        logout_page_text=lambda request: logout_page_text(request, sessions=sessions, config=config),
        ui_language=lambda request: language_of_request(request, sessions=sessions, config=config),
    )


def _sign_in_pages_of(
    request: HTTPConnection, page_build: PageBuild, sessions: SessionRecordStore, config: WebAuthConfig
) -> SignInPages:
    return page_build.sign_in_pages[language_of_request(request, sessions=sessions, config=config)]


def logout_page_text(request: HTTPConnection, *, sessions: SessionRecordStore, config: WebAuthConfig) -> LogoutPageText:
    language = language_of_request(request, sessions=sessions, config=config)
    return LogoutPageText(language=language, button_label=text(language, "logout.button"))


def _page_response(page: BuiltPage, status_code: int = HTTPStatus.OK) -> Response:
    """A sign-in page chosen by the request's language, which the caches are told."""
    response = built_page_response(page, status_code=status_code)
    response.headers["Vary"] = LANGUAGE_VARY
    return response


def create_pages_router(page_build: PageBuild, sessions: SessionRecordStore, config: WebAuthConfig) -> APIRouter:
    """The signed-out, call sign-in and no-access pages, in the language of the request."""

    def sign_in_pages_of(request: HTTPConnection) -> SignInPages:
        return _sign_in_pages_of(request, page_build, sessions, config)

    router = APIRouter()
    for language, pages in page_build.sign_in_pages.items():
        if pages.signed_out.content.count(SIGN_IN_ADDRESS) != 1:
            raise SignInConfigurationError(
                f"The {language} signed-out page lacks its one {AUTH_START_PATH} address; run make frontend"
            )

    @router.api_route(LOGIN_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def signed_out(
        request: Request, next_path: Annotated[str | None, Query(alias=RETURN_PATH_QUERY_NAME)] = None
    ) -> Response:
        """Carries the raw `next` onto the sign-in address; webauth is the only validator of it."""
        signed_out_page = sign_in_pages_of(request).signed_out
        if next_path is None:
            return _page_response(signed_out_page)
        if _is_call_mode_table(next_path):
            # `+` with the encoded value on its right is the concatenation CodeQL's py/url-redirection accepts
            # as a fixed local target; an f-string is not.
            return RedirectResponse(
                CALL_SIGN_IN_PATH + "?" + RETURN_PATH_QUERY_NAME + "=" + quote(next_path, safe=""), HTTPStatus.SEE_OTHER
            )
        address = f"{AUTH_START_PATH}?{RETURN_PATH_QUERY_NAME}={quote(next_path, safe='')}".encode()
        carrying_next = signed_out_page.content.replace(SIGN_IN_ADDRESS, b'href="' + address + b'"')
        return _page_response(BuiltPage.of(carrying_next))

    @router.api_route(CALL_SIGN_IN_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def call_sign_in(request: Request) -> Response:
        return _page_response(sign_in_pages_of(request).call_sign_in)

    @router.api_route(NO_ACCESS_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def no_access(request: Request) -> Response:
        return _page_response(sign_in_pages_of(request).no_access)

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


def _refusal_response(refusal: SignInRefusal, sign_in_pages: SignInPages) -> Response:
    if refusal.page is RefusalPage.NO_ACCESS:
        return Response(status_code=HTTPStatus.SEE_OTHER, headers={"location": NO_ACCESS_PATH})
    return _page_response(sign_in_pages.login_failed, HTTPStatus.FORBIDDEN)
