import json
from datetime import timedelta
from typing import TYPE_CHECKING
from urllib.parse import urlencode, urlsplit

import pytest
import structlog.testing
from fastapi.testclient import TestClient
from webauth.config import installed_web_auth_config
from webauth.middleware.security_headers import STRICT_TRANSPORT_SECURITY
from webauth.ports import AccountEventKind

from skat.host.app import Clocks, create_app
from skat.web.constants import (
    ACCOUNT_CONSOLE_PATH,
    ACCOUNT_PATH,
    AUTH_CALLBACK_PATH,
    AUTH_SESSION_PATH,
    AUTH_START_PATH,
    CALL_SIGN_IN_PATH,
    HEALTH_LIVE_PATH,
    HEALTH_PATH,
    LOGIN_PATH,
    LOGOUT_PATH,
    MANIFEST_PATH,
    NO_ACCESS_PATH,
    SERVICE_WORKER_PATH,
    SIGN_IN_PATHS,
    WEB_PUSH_KEY_PATH,
)
from skat.web.words import SOURCE_LANGUAGE
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import in_memory_tables
from tests.support.in_memory_stores import in_memory_stores, single_pod
from tests.support.page_build import (
    ANNOUNCER_STYLE_HASH,
    CALL_PAGE_MODULE,
    CALL_PAGE_SCRIPT_HASHES,
    FIXTURE_DIRECTORY,
    FIXTURE_SCRIPT_HASH,
    IMMUTABLE_FILE,
    SIGN_IN_FONT,
    SIGN_IN_STYLESHEET,
    VERSION_FILE,
    served_page,
)
from tests.support.sign_in_settings import LOGIN_GROUP, TEST_ISSUER, TEST_PUBLIC_ORIGIN, SignInSettings
from tests.support.signed_in import SignedInMember, signed_in_member
from tests.support.skat_issuer import SkatIssuer

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = pytest.mark.integration

BROWSER_ACCEPT = {"accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
FETCH_ACCEPT = {"accept": "application/json"}
LOOKALIKE_PATHS = [
    "/health/",
    "/HEALTH",
    f"{TEST_PUBLIC_ORIGIN}//health",
    "/auth/start/",
    "/auth/callback/x",
    "/login/",
    f"{CALL_SIGN_IN_PATH}/",
    f"{CALL_SIGN_IN_PATH}.html",
    CALL_SIGN_IN_PATH.upper(),
    "/LOGIN",
    "/no-access/x",
    "/static/css/skat.css",
    f"{SIGN_IN_STYLESHEET}/",
    f"{SIGN_IN_FONT}/",
    "/_app/immutable/assets/..%2Ffixture-font.woff2",
    "/_app/immutable/assets/..%2Fx.js",
    "/_app/immutable/assets/%2e%2e/x.js",
    "/_app/immutable/%2e%2e/version.json",
    "/_app/immutable/",
    "/logout/",
    f"{SIGN_IN_PATHS.backchannel_logout_path}/",
    f"{SIGN_IN_PATHS.backchannel_logout_path}x",
    SIGN_IN_PATHS.backchannel_logout_path.upper(),
]
SIGN_IN_PAGES = {
    LOGIN_PATH: "login.html",
    NO_ACCESS_PATH: "no-access.html",
    CALL_SIGN_IN_PATH: "login/framed.html",
}
LOGIN_FAILED_PAGE = "login-failed.html"
FORM_POST = {"content-type": "application/x-www-form-urlencoded"}
SAME_ORIGIN_FORM_POST = {**FORM_POST, "origin": TEST_PUBLIC_ORIGIN}
CROSS_SITE_FORM_POST = {**FORM_POST, "origin": "https://evil.example"}
EXPECTED_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; base-uri 'self'; "
    f"script-src 'self' '{FIXTURE_SCRIPT_HASH}' '{CALL_PAGE_SCRIPT_HASHES['de']}' '{CALL_PAGE_SCRIPT_HASHES['en']}'; "
    f"style-src 'self' 'unsafe-hashes' '{ANNOUNCER_STYLE_HASH}'; "
    "connect-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; "
    "manifest-src 'self'; worker-src 'self'; frame-src 'none'; frame-ancestors 'none'; form-action 'self'"
)
SESSION_LIFETIME = timedelta(hours=12)


def assert_kept_a_year_by_the_browser_alone(cache_control: str) -> None:
    directives = dict(directive.partition("=")[::2] for directive in cache_control.replace(" ", "").split(","))
    assert "private" in directives
    assert "public" not in directives
    assert "immutable" in directives
    assert int(directives["max-age"]) >= timedelta(days=365).total_seconds()


class Application:
    """create_app over stores the test holds, reached through an https client like a browser's."""

    def __init__(self, sign_in: SignInSettings, **options) -> None:
        self.stores = in_memory_stores()
        self.issuer = SkatIssuer(sign_in)
        self.app = create_app(
            sign_in.settings,
            page_build=FIXTURE_DIRECTORY,
            tables=in_memory_tables(),
            rule_sets=in_memory_rule_sets(),
            stores=self.stores,
            issuer_calls=self.issuer.calls,
            **options,
            **single_pod(),
        )
        self.config = installed_web_auth_config(self.app)
        self.client = TestClient(self.app, base_url=TEST_PUBLIC_ORIGIN, follow_redirects=False)

    def seed(self) -> SignedInMember:
        return signed_in_member(self.stores, self.config)

    def request(
        self, method: str, path: str, member: SignedInMember | None = None, *, body: bytes = b"", **headers: str
    ):
        if member is not None:
            headers = {**headers, "cookie": member.session.cookie_header}
        return self.client.request(method, path, headers=headers, content=body)

    def post_logout_token(self, subject: str, **headers: str):
        """What the issuer's back-channel logout sends: a form post with no origin, cookie or fetch metadata."""
        body = urlencode({"logout_token": self.issuer.logout_token(subject)}).encode()
        url = f"http://skat:8080{SIGN_IN_PATHS.backchannel_logout_path}"
        return self.request("POST", url, body=body, **{**FORM_POST, **headers})

    def get(self, path: str, member: SignedInMember | None = None, **headers: str):
        return self.request("GET", path, member, **headers)


@pytest.fixture
def application(sign_in_settings: Callable[..., SignInSettings]) -> Application:
    return Application(sign_in_settings())


class TestSignedOut:
    def test_a_navigation_to_the_home_page_is_sent_to_the_sign_in_page(self, application):
        response = application.get("/", **BROWSER_ACCEPT)
        assert response.status_code == 302
        assert urlsplit(response.headers["location"]).path == LOGIN_PATH

    def test_a_navigation_to_the_account_console_is_sent_to_the_sign_in_page(self, application):
        response = application.get(ACCOUNT_CONSOLE_PATH, **BROWSER_ACCEPT)
        assert response.status_code == 302
        assert urlsplit(response.headers["location"]).path == LOGIN_PATH

    @pytest.mark.parametrize(
        ("path", "headers"),
        [
            ("/", FETCH_ACCEPT),
            (ACCOUNT_PATH, FETCH_ACCEPT),
            (ACCOUNT_CONSOLE_PATH, FETCH_ACCEPT),
            ("/", {"accept": "*/*"}),
            (WEB_PUSH_KEY_PATH, FETCH_ACCEPT),
        ],
    )
    def test_a_call_that_is_not_a_navigation_gets_401_and_no_location(self, application, path, headers):
        response = application.get(path, **headers)
        assert response.status_code == 401
        assert "location" not in response.headers

    def test_the_health_check_answers_only_its_status(self, application):
        assert application.get(HEALTH_PATH).json() == {"status": "ok"}
        assert application.client.head(HEALTH_PATH).status_code == 200

    def test_the_sign_in_start_is_public(self, application):
        response = application.get(AUTH_START_PATH, **BROWSER_ACCEPT)
        assert response.status_code == 303
        assert response.headers["location"].startswith(TEST_ISSUER)

    @pytest.mark.parametrize("path", [SIGN_IN_STYLESHEET, *SIGN_IN_PAGES])
    def test_the_sign_in_pages_and_their_stylesheets_are_public(self, application, path):
        assert application.get(path, **BROWSER_ACCEPT).status_code == 200

    def test_the_built_sign_in_stylesheet_is_public_as_immutable_css(self, application):
        response = application.get(SIGN_IN_STYLESHEET, **FETCH_ACCEPT)
        assert (response.status_code, response.headers["content-type"]) == (200, "text/css; charset=utf-8")
        assert_kept_a_year_by_the_browser_alone(response.headers["cache-control"])

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @pytest.mark.parametrize("path", [CALL_PAGE_MODULE, IMMUTABLE_FILE, SIGN_IN_FONT])
    def test_every_immutable_file_is_public_and_kept_a_year_by_the_browser_alone(self, application, path, method):
        response = application.request(method, path, **FETCH_ACCEPT)

        assert response.status_code == 200
        assert_kept_a_year_by_the_browser_alone(response.headers["cache-control"])

    @pytest.mark.parametrize(
        "path",
        [
            pytest.param("/_app/env.js", id="build file outside the immutable directory"),
            pytest.param("/_app/immutable", id="immutable directory itself"),
            pytest.param("/", id="start page"),
            pytest.param(MANIFEST_PATH, id="manifest"),
            pytest.param("/icon-192.png", id="small icon"),
            pytest.param("/icon-512.png", id="large icon"),
        ],
    )
    def test_every_file_and_page_that_is_not_public_stays_behind_the_sign_in(self, application, path):
        assert application.get(path, **FETCH_ACCEPT).status_code == 401

    @pytest.mark.parametrize(
        "path",
        [
            pytest.param(VERSION_FILE, id="the version file, which the page asks for on every focus"),
            pytest.param(SERVICE_WORKER_PATH, id="the service worker, which a signed-out device updates"),
        ],
    )
    def test_what_must_reach_a_device_without_a_session_is_public_and_revalidated(self, application, path):
        response = application.get(path, **FETCH_ACCEPT)

        assert (response.status_code, response.headers["cache-control"]) == (200, "no-cache")

    @pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
    @pytest.mark.parametrize(
        "path", [LOGIN_PATH, CALL_SIGN_IN_PATH, NO_ACCESS_PATH, VERSION_FILE, IMMUTABLE_FILE, SERVICE_WORKER_PATH]
    )
    def test_a_write_to_a_public_path_without_a_session_meets_the_gate(self, application, path, method):
        response = application.request(method, path, **{"sec-fetch-site": "same-origin"})
        assert response.status_code == 401
        assert "location" not in response.headers

    def test_a_font_the_sign_in_stylesheet_references_is_public_with_its_content_type(self, application):
        response = application.get(SIGN_IN_FONT, **BROWSER_ACCEPT)
        assert (response.status_code, response.headers["content-type"]) == (200, "font/woff2")

    @pytest.mark.parametrize("path", LOOKALIKE_PATHS)
    def test_a_path_that_only_looks_like_a_public_path_is_gated(self, application, path):
        response = application.get(path, **BROWSER_ACCEPT)
        assert response.status_code in {302, 401}

    def test_a_foreign_host_header_changes_nothing_about_the_redirect(self, application):
        plain = application.get("/", **BROWSER_ACCEPT)
        foreign = application.get("/", **BROWSER_ACCEPT, host="evil.example")
        assert foreign.status_code == 302
        assert foreign.headers["location"] == plain.headers["location"]
        assert all("evil.example" not in value for value in foreign.headers.values())


class TestSignedIn:
    def test_a_member_reaches_the_start_page(self, application):
        assert application.get("/", application.seed(), **BROWSER_ACCEPT).status_code == 200

    def test_a_session_of_another_application_instance_is_refused(self, sign_in_settings):
        sign_in = sign_in_settings()
        first, second = Application(sign_in), Application(sign_in)
        member = first.seed()
        assert second.get("/", member, **BROWSER_ACCEPT).status_code == 302
        assert second.get(ACCOUNT_PATH, member, **FETCH_ACCEPT).status_code == 401


class TestSignInPages:
    @pytest.mark.parametrize("signed_in", [False, True])
    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @pytest.mark.parametrize("path", SIGN_IN_PAGES)
    def test_the_page_is_the_same_static_page_for_everyone_and_never_redirects(
        self, application, path, method, signed_in
    ):
        member = application.seed() if signed_in else None

        response = application.request(method, path, member, **BROWSER_ACCEPT)

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "location" not in response.headers
        assert response.content == (served_page(SIGN_IN_PAGES[path], SOURCE_LANGUAGE) if method == "GET" else b"")
        assert member is None or application.stores.sessions.load(member.session.session_id) is not None


class TestSessionProbe:
    @pytest.mark.parametrize(("signed_in", "status"), [(True, 204), (False, 401)], ids=["signed in", "signed out"])
    def test_answers_whether_the_gate_admits_the_session_the_call_frame_asks_about(
        self, application, signed_in, status
    ):
        member = application.seed() if signed_in else None

        assert application.get(AUTH_SESSION_PATH, member, **FETCH_ACCEPT).status_code == status


class TestLogout:
    def cleared_cookie_paths(self, response):
        cleared = {}
        for raw in response.headers.get_list("set-cookie"):
            _, *attributes = raw.split("; ")
            if "max-age=0" in (attribute.lower() for attribute in attributes):
                path = next(a for a in attributes if a.lower().startswith("path="))
                cleared[raw.split("=", 1)[0]] = f"Path={path.split('=', 1)[1]}"
        return cleared

    def expected_cleared_paths(self, application):
        return {application.config.session_cookie_name: "Path=/"}

    def test_a_logout_from_skats_public_origin_ends_the_members_session_and_answers_the_end_session_page(
        self, application
    ):
        member = application.seed()

        response = application.request("POST", LOGOUT_PATH, member, **SAME_ORIGIN_FORM_POST)

        assert response.status_code == 200
        assert f'<form method="post" action="{application.issuer.discovered("end_session_endpoint")}">' in response.text
        assert response.headers["cache-control"] == "no-store"
        assert "form-action https://issuer.test.invalid" in response.headers["content-security-policy"]
        assert application.stores.sessions.load(member.session.session_id) is None
        assert self.cleared_cookie_paths(response) == self.expected_cleared_paths(application)

    def test_a_logout_from_an_origin_other_than_skats_public_origin_is_refused_and_keeps_the_session(self, application):
        member = application.seed()

        response = application.request("POST", LOGOUT_PATH, member, **CROSS_SITE_FORM_POST)

        assert response.status_code == 403
        assert "location" not in response.headers
        assert self.cleared_cookie_paths(response) == {}
        assert application.stores.sessions.load(member.session.session_id) is not None


class TestBackchannelLogout:
    def test_the_issuers_logout_ends_every_session_of_the_account_in_skats_store_and_logs_only_its_subject(
        self, application
    ):
        member = application.seed()
        other_device = signed_in_member(application.stores, application.config, account=member.account)
        other_member = application.seed()

        with structlog.testing.capture_logs() as logs:
            response = application.post_logout_token(member.account.id, host="skat:8080")

        assert response.status_code == 200
        assert application.stores.sessions.load(member.session.session_id) is None
        assert application.stores.sessions.load(other_device.session.session_id) is None
        assert application.stores.sessions.load(other_member.session.session_id) is not None
        ended = [log for log in logs if log.get("kind") == AccountEventKind.BACKCHANNEL_LOGOUT.value]
        assert [log["sub"] for log in ended] == [member.account.id]
        assert member.account.username not in json.dumps(logs)


class TestRevalidation:
    def test_the_admitted_callback_that_sets_the_session_cookie_is_never_stored(self, application):
        start = application.get(AUTH_START_PATH, **BROWSER_ACCEPT)
        query = application.issuer.authorize(
            start.headers["location"], subject="anna", claims=application.issuer.sign_in_claims("anna", [LOGIN_GROUP])
        )

        callback = application.get(f"{AUTH_CALLBACK_PATH}?{query}", **BROWSER_ACCEPT)

        assert (callback.status_code, callback.headers["location"]) == (303, "/")
        assert callback.headers["cache-control"] == "no-store"
        assert start.headers["cache-control"] == "no-store"

    def test_a_refused_callback_answer_is_not_stored(self, application):
        response = application.get(AUTH_CALLBACK_PATH, **BROWSER_ACCEPT)
        assert (response.status_code, response.content) == (403, served_page(LOGIN_FAILED_PAGE, SOURCE_LANGUAGE))
        assert response.headers["cache-control"] == "no-store"


class TestSessionLifetime:
    def test_a_session_ends_after_twelve_hours(self, sign_in_settings):
        now = [1_800_000_000.0]
        application = Application(sign_in_settings(), clocks=Clocks(wall=lambda: now[0]))
        member = application.seed()

        now[0] += SESSION_LIFETIME.total_seconds() - 1
        assert application.get("/", member, **BROWSER_ACCEPT).status_code == 200
        now[0] += 2
        assert application.get("/", member, **BROWSER_ACCEPT).status_code == 302


class TestPageBuildAssets:
    def test_a_signed_in_fetch_of_an_immutable_file_is_kept_a_year_by_the_browser_alone(self, application):
        response = application.get(IMMUTABLE_FILE, application.seed(), **FETCH_ACCEPT)

        assert response.status_code == 200
        assert_kept_a_year_by_the_browser_alone(response.headers["cache-control"])

    def test_the_not_modified_answer_for_an_immutable_file_carries_the_same_cache_control(self, application):
        member = application.seed()
        etag = application.get(IMMUTABLE_FILE, member).headers["etag"]

        response = application.get(IMMUTABLE_FILE, member, **{"if-none-match": etag})

        assert response.status_code == 304
        assert_kept_a_year_by_the_browser_alone(response.headers["cache-control"])

    @pytest.mark.parametrize("path", ["/_app/immutable/absent.js", "/_app/absent.json"])
    def test_a_signed_in_miss_below_the_app_directory_is_never_stored(self, application, path):
        response = application.get(path, application.seed(), **FETCH_ACCEPT)

        assert (response.status_code, response.headers["cache-control"]) == (404, "no-store")

    def test_the_version_file_is_revalidated_on_every_use(self, application):
        response = application.get(VERSION_FILE, application.seed(), **FETCH_ACCEPT)

        assert (response.status_code, response.headers["cache-control"]) == (200, "no-cache")


class TestSecurityHeaders:
    @pytest.mark.parametrize(
        ("method", "path", "signed_in", "headers", "status"),
        [
            ("GET", "/", False, BROWSER_ACCEPT, 302),
            ("GET", IMMUTABLE_FILE, False, FETCH_ACCEPT, 200),
            ("GET", "/", False, FETCH_ACCEPT, 401),
            ("GET", ACCOUNT_PATH, False, FETCH_ACCEPT, 401),
            ("GET", ACCOUNT_CONSOLE_PATH, False, BROWSER_ACCEPT, 302),
            ("GET", HEALTH_PATH, False, {}, 200),
            ("HEAD", HEALTH_PATH, False, {}, 200),
            ("GET", HEALTH_LIVE_PATH, False, {}, 200),
            ("HEAD", HEALTH_LIVE_PATH, False, {}, 200),
            ("GET", AUTH_START_PATH, False, BROWSER_ACCEPT, 303),
            ("GET", AUTH_CALLBACK_PATH, False, {}, 403),
            *[("GET", path, False, BROWSER_ACCEPT, 200) for path in [*SIGN_IN_PAGES, SIGN_IN_STYLESHEET, SIGN_IN_FONT]],
            ("POST", LOGOUT_PATH, False, CROSS_SITE_FORM_POST, 403),
            *[("GET", path, False, BROWSER_ACCEPT, 302) for path in LOOKALIKE_PATHS],
            ("GET", "/", True, BROWSER_ACCEPT, 200),
            ("GET", ACCOUNT_CONSOLE_PATH, True, BROWSER_ACCEPT, 303),
            ("GET", IMMUTABLE_FILE, True, FETCH_ACCEPT, 200),
            ("GET", "/unknown", True, BROWSER_ACCEPT, 404),
        ],
    )
    def test_every_answer_carries_the_headers(self, application, method, path, signed_in, headers, status):
        member = application.seed() if signed_in else None
        response = application.request(method, path, member, **headers)
        assert response.status_code == status
        assert response.headers["content-security-policy"] == EXPECTED_CONTENT_SECURITY_POLICY
        assert "display-capture=()" in response.headers["permissions-policy"]
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert "referrer-policy" in response.headers
        assert response.headers["strict-transport-security"] == STRICT_TRANSPORT_SECURITY
