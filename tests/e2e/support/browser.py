from contextlib import suppress
from http import HTTPMethod, HTTPStatus
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error as PlaywrightError

from skat.web.constants import AUTH_CALLBACK_PATH, AUTH_SESSION_PATH, AUTH_START_PATH
from skat.web.sign_in import DOCUMENT_DESTINATION, FETCH_DESTINATION_HEADER
from skat.web.words import SOURCE_LANGUAGE, text
from tests.support.sign_in_settings import LOGIN_GROUP

if TYPE_CHECKING:
    from collections.abc import Callable

    from playwright.sync_api import APIResponse, ConsoleMessage, Page, Request, Route

    from tests.e2e.support.server import RunningServer

LEGAL_ORIGIN = "https://hallucinai.de"
LEGAL_LINKS = {
    "legal.imprint": f"{LEGAL_ORIGIN}/impressum#skat",
    "legal.privacy": f"{LEGAL_ORIGIN}/datenschutz#skat",
    "legal.terms": f"{LEGAL_ORIGIN}/nutzungsbedingungen#skat",
}
ACCOUNT_AVATAR = ".account-button"
ACCOUNT_MENU = "#accountMenu"
# Chromium words a 401 answer to a fetch like this, and names the address in the message location.
SIGNED_OUT_ANSWER_LINE = "Failed to load resource: the server responded with a status of 401 (Unauthorized)"
NEW_TABLE_BUTTON = text(SOURCE_LANGUAGE, "start.newTable")
REDIRECT_STATUSES = frozenset(
    {
        HTTPStatus.MOVED_PERMANENTLY,
        HTTPStatus.FOUND,
        HTTPStatus.SEE_OTHER,
        HTTPStatus.TEMPORARY_REDIRECT,
        HTTPStatus.PERMANENT_REDIRECT,
    }
)
MAX_REDIRECT_HOPS = 10
CHROMIUM_ERROR_PAGE_URL = "chrome-error://chromewebdata/"
# A tap target is at least this many CSS pixels on each side.
TAP_TARGET_PIXELS = 44
REPORTING_QUERY = "?reported"
# A request on a connection the server closed for idling meets a reset. Playwright retries only that error, so sending
# a request again, a write included, is safe.
RESET_RETRIES = 3


def serving(page: Page) -> Callable[[float], object]:
    """The pause between two polls that keeps `page` served: the sync API runs the page's routed requests, and the
    requests of the app a poll waits for, only while the page's own thread waits.
    """
    return lambda seconds: page.wait_for_timeout(seconds * 1000)


def pass_on(
    route: Route, *, url: str | None = None, headers: dict[str, str] | None = None, max_redirects: int | None = None
) -> APIResponse:
    """The server's answer to the routed request, sent on by Playwright, whose idle connection the server may close."""
    return route.fetch(url=url, headers=headers, max_redirects=max_redirects, max_retries=RESET_RETRIES)


def request_from_server(
    person: Page,
    url: str,
    *,
    method: HTTPMethod = HTTPMethod.GET,
    data: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> APIResponse:
    """The server's answer to a request the test sends itself, past the page, with `person`'s cookies."""
    return person.request.fetch(url, method=method, data=data, headers=headers, max_retries=RESET_RETRIES)


def wait_until_sent_requests_are_reported(page: Page) -> None:
    """Waits until every request the page sent so far has reached the test's `request` listeners.

    The browser reports its requests in the order it sends them, so the report of one more request sent now means
    the report of every earlier one: a test that proves a page sends no request again reads its list after this.
    """
    with page.expect_request(lambda request: request.url.endswith(REPORTING_QUERY)):
        page.evaluate("query => fetch(`/${query}`, { cache: 'no-store' })", REPORTING_QUERY)


def hide_the_tab(page: Page, *, hidden: bool) -> None:
    page.evaluate(
        """hidden => {
            Object.defineProperty(document, "hidden", { configurable: true, get: () => hidden });
            document.dispatchEvent(new Event("visibilitychange"));
        }""",
        hidden,
    )


def record_page_errors(
    page: Page, page_errors: list[str], *, console: bool = True, signed_out_session_check_origin: str | None = None
) -> Page:
    """Every script error and, with `console`, every console error or warning (a policy violation among them).

    A flow that runs the sign-in re-check names the origin it asks: the 401 the session probe answers a signed-out
    person there is the re-check's truthful answer, and no other line or status at that address passes.
    """
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    if console:
        signed_out_answer = (
            None
            if signed_out_session_check_origin is None
            else (f"{signed_out_session_check_origin}{AUTH_SESSION_PATH}", SIGNED_OUT_ANSWER_LINE)
        )

        def record(message: ConsoleMessage) -> None:
            if message.type not in {"error", "warning"}:
                return
            if signed_out_answer == (message.location["url"], message.text):
                return
            page_errors.append(f"{message.type}: {message.text}")

        page.on("console", record)
    return page


def fetch_destination_of(request: Request) -> str:
    """What the browser sends as `Sec-Fetch-Dest` for a navigation: `document` for a top frame, `iframe` for a child."""
    try:
        frame = request.frame
    except PlaywrightError:
        # A new window's first request is issued before its frame exists, and a window's frame is a top frame.
        return DOCUMENT_DESTINATION
    return DOCUMENT_DESTINATION if frame.parent_frame is None else "iframe"


def subject_of(username: str) -> str:
    """The issuer's subject of the person `username`, which is their account id once they signed in."""
    return f"subject-{username}"


def sign_in_at_issuer(
    page: Page, server: RunningServer, *, username: str, groups: list[str] | None = None
) -> list[str]:
    """Answer every sign-in start like a person who signs in at the issuer, without leaving Skat's origin.

    Playwright calls a route handler only for the first address of a redirect chain, so the handler steps the
    chain of each `GET` navigation to Skat itself, a hop at a time, sending the `Sec-Fetch-Dest` the browser would
    (`document` for a top frame, `iframe` for a child). At the start route it keeps the start's own answer, so its
    pending-login cookie reaches the browser, and swaps only its redirect to the issuer for the callback the issuer
    would send the browser to. A chain that leaves Skat's origin or ends before the start route gets its first
    answer as it is, so the browser follows the rest itself with its own header and a frame keeps its address;
    those hops are side-effect-free `GET`s. Every other request meets the browser unchanged.

    The person signs in as `username` in the Skat group unless `groups` names others. The route is on the page's
    context, so a window the page opens signs in the same way. Returns the start addresses it answered, which is
    the one count of sign-ins started on the pages it routes.
    """
    started: list[str] = []

    def answer(route: Route) -> None:
        request = route.request
        if (
            request.method != "GET"
            or not request.is_navigation_request()
            or urlsplit(request.url).netloc != urlsplit(server.base_url).netloc
        ):
            route.fallback()
            return
        headers = {**request.headers, FETCH_DESTINATION_HEADER: fetch_destination_of(request)}
        first_hop = None
        url = request.url
        for _ in range(MAX_REDIRECT_HOPS):
            hop = pass_on(route, url=url, headers=headers, max_redirects=0)
            first_hop = first_hop or hop
            if urlsplit(url).path == AUTH_START_PATH:
                started.append(url)
                query = server.issuer.authorize(
                    hop.headers["location"],
                    subject=subject_of(username),
                    claims=server.issuer.sign_in_claims(username, [LOGIN_GROUP] if groups is None else groups),
                )
                route.fulfill(
                    response=hop,
                    status=HTTPStatus.SEE_OTHER,
                    headers={**hop.headers, "location": f"{server.base_url}{AUTH_CALLBACK_PATH}?{query}"},
                )
                return
            location = hop.headers.get("location")
            if hop.status not in REDIRECT_STATUSES or location is None:
                break
            url = urljoin(url, location)
            if urlsplit(url).netloc != urlsplit(server.base_url).netloc:
                break
        route.fulfill(response=first_hop)

    page.context.route("**/*", answer)
    return started


def open_documents(page: Page) -> list[str]:
    """The reader answers the document URLs the page requests from now on."""
    requested: list[str] = []
    page.on(
        "request",
        lambda request: requested.append(request.url) if request.resource_type == "document" else None,
    )
    return requested


def go_to_the_issuer(page: Page, url: str) -> list[str]:
    """Open `url` in a page that nothing routes, so Chromium follows the chain itself with its own `Sec-Fetch-Dest`.

    The chain ends at the issuer, which names no server, so the navigation fails there; a test that calls this
    appends `TEST_ISSUER` to its expected request failures. Returns the document addresses the page requested.
    """
    documents = open_documents(page)
    with suppress(PlaywrightError):
        page.goto(url)
    # `goto` fails before Chromium commits its error page; a navigation the caller starts next would be cut off by it.
    page.wait_for_url(CHROMIUM_ERROR_PAGE_URL)
    return documents


def abort_request(route: Route) -> None:
    route.abort()
