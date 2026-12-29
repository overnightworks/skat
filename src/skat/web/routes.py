from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, cast

from agents.mcp_wire import MCP_ENDPOINT_PATH
from fastapi import APIRouter, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from webauth.dependencies import request_theme
from webauth.page_shell import PageBuildError, PageShell, SignInPageAddresses
from webauth.policies import PathRules, PublicRule

from skat.web.constants import (
    APP_ASSET_PATH,
    CALL_SIGN_IN_PATH,
    HEALTH_LIVE_PATH,
    HEALTH_PATH,
    HOME_PATH,
    LOGIN_PATH,
    MANIFEST_PATH,
    NO_ACCESS_PATH,
    SERVICE_WORKER_PATH,
)
from skat.web.languages import APP_LANGUAGES, language_of_request
from skat.web.mcp import Exclusion, excluded
from skat.web.secret_files import StartRefusedError

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

    from starlette.exceptions import HTTPException
    from webauth.page_shell import BuiltSignInPages, FramedSignInPage

BUILD_DIRECTORY = Path(__file__).parent / "build"
READ_METHODS = ["GET", "HEAD"]
# The files of the build's root that the installed app and its push need, each with the type it is served as. The page
# links the manifest with credentials, so the session gate keeps it and its icons behind the sign-in.
ROOT_FILES = {
    MANIFEST_PATH: "application/manifest+json",
    "/icon-192.png": "image/png",
    "/icon-512.png": "image/png",
    SERVICE_WORKER_PATH: "text/javascript",
}
# A push subscription outlives a session by far, and a repaired worker must reach its device without one.
WORKER_PUBLIC_RULE = PublicRule(PathRules(exact=frozenset({SERVICE_WORKER_PATH})), methods=frozenset(READ_METHODS))
# The first path segments that answer machines: an unknown address below them keeps its plain 404.
_MACHINE_SEGMENTS = frozenset({"api", MCP_ENDPOINT_PATH.strip("/"), HEALTH_PATH.strip("/"), APP_ASSET_PATH.strip("/")})


class PageBuildRefusedError(StartRefusedError):
    """The page build is not where the server expects it, or holds a page the server refuses to serve."""


@dataclass(frozen=True)
class BuiltPages:
    """What `make frontend` wrote, read once at the start: the shell, the sign-in pages and the framed call sign-in
    page, with what their policy and the session gate take from them."""

    build: Path
    shell: PageShell
    sign_in: BuiltSignInPages
    framed: FramedSignInPage

    @property
    def script_hashes(self) -> tuple[str, ...]:
        return (*self.shell.script_hashes, *self.framed.script_hashes)

    @property
    def public_rules(self) -> tuple[PublicRule, ...]:
        return (self.sign_in.public_rule, self.framed.public_rule, WORKER_PUBLIC_RULE)


def load_built_pages(build: Path) -> BuiltPages:
    """Reads the build once; a page is served in the language the request's session and browser ask for."""
    missing = [path for path in ROOT_FILES if not (build / path.lstrip("/")).is_file()]
    if missing:
        raise PageBuildRefusedError(
            f"The page build under {build} is refused: it lacks {', '.join(missing)}; run make frontend"
        )
    try:
        shell = PageShell.load(build, APP_LANGUAGES, language_of=language_of_request, theme_of=request_theme)
        return BuiltPages(
            build=build,
            shell=shell,
            sign_in=shell.load_sign_in_pages(SignInPageAddresses(signed_out=LOGIN_PATH, no_access=NO_ACCESS_PATH)),
            framed=shell.load_framed_sign_in_page(CALL_SIGN_IN_PATH),
        )
    except PageBuildError as refusal:
        raise PageBuildRefusedError(f"The page build under {build} is refused: {refusal}; run make frontend") from None


def unknown_address_handler(pages: BuiltPages) -> Callable[[Request, Exception], Awaitable[Response]]:
    """The app's answer to an HTTP error: a 404 for a page request gets the built shell, so the page's own error
    route shows; every other error keeps FastAPI's answer."""

    async def answer(request: Request, error: Exception) -> Response:
        refusal = cast("HTTPException", error)
        asks_for_page = request.method in READ_METHODS and "text/html" in request.headers.get("accept", "")
        first_segment = request.url.path.lstrip("/").partition("/")[0]
        if refusal.status_code != HTTPStatus.NOT_FOUND or not asks_for_page or first_segment in _MACHINE_SEGMENTS:
            return await http_exception_handler(request, refusal)
        return await run_in_threadpool(pages.shell.page, request, status_code=HTTPStatus.NOT_FOUND)

    return answer


def _root_file(file: Path, media_type: str) -> Callable[[], Response]:
    def serve() -> Response:
        # Their names stay across releases, so a browser asks again before it uses what it holds.
        return FileResponse(file, media_type=media_type, headers={"Cache-Control": "no-cache"})

    return serve


def create_router(
    pages: BuiltPages, database_ready: Callable[[], Awaitable[bool]] | None, pod_alive: Callable[[], bool]
) -> APIRouter:
    router = APIRouter()

    @router.api_route(HEALTH_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.READINESS_PROBE))
    async def health() -> JSONResponse:
        if database_ready is None or await database_ready():
            return JSONResponse({"status": "ok"})
        return JSONResponse({"status": "unavailable"}, status_code=HTTPStatus.SERVICE_UNAVAILABLE)

    @router.api_route(HEALTH_LIVE_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.LIVENESS_PROBE))
    async def health_live() -> JSONResponse:
        if pod_alive():
            return JSONResponse({"status": "ok"})
        return JSONResponse({"status": "dead"}, status_code=HTTPStatus.SERVICE_UNAVAILABLE)

    @router.api_route(HOME_PATH, methods=READ_METHODS, openapi_extra=excluded(Exclusion.BROWSER_PAGE))
    def home_page(request: Request) -> Response:
        return pages.shell.page(request)

    for path, media_type in ROOT_FILES.items():
        router.add_api_route(
            path,
            _root_file(pages.build / path.lstrip("/"), media_type),
            methods=READ_METHODS,
            openapi_extra=excluded(Exclusion.BROWSER_PAGE),
        )

    # APIRouter.mount takes an app; include_router carries a Mount over.
    router.routes.append(pages.shell.asset_mount)
    return router
