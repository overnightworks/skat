import re
import shutil
from typing import ClassVar

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.exceptions import HTTPException
from webauth.policies import SecurityHeadersPolicy, default_content_security_policy

from skat.web.constants import (
    APP_ASSET_PATH,
    HEALTH_LIVE_PATH,
    HEALTH_PATH,
    HOME_PATH,
    MANIFEST_PATH,
    SERVICE_WORKER_PATH,
)
from skat.web.routes import PageBuildRefusedError, create_router, load_built_pages, unknown_address_handler
from skat.web.sign_in import build_web_auth
from tests.support.in_memory_stores import in_memory_stores
from tests.support.page_build import FIXTURE_DIRECTORY, fixture_pages, served_shell
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.skat_issuer import configs_built_from, discovery_calls

pytestmark = pytest.mark.integration


class Database:
    """The readiness of the database the route asks, set by the test."""

    def __init__(self) -> None:
        self.ready = True

    async def __call__(self) -> bool:
        return self.ready


@pytest.fixture
def database() -> Database:
    return Database()


class Pod:
    """Whether the pod is still alive, the answer the liveness route asks, set by the test."""

    def __init__(self) -> None:
        self.alive = True

    def __call__(self) -> bool:
        return self.alive


@pytest.fixture
def pod() -> Pod:
    return Pod()


@pytest.fixture
def application(sign_in_settings, database, pod):
    """The page routes behind webauth, which answers the language a page is served in."""
    application = FastAPI()
    settings = sign_in_settings().settings
    pages = fixture_pages()
    auth = build_web_auth(
        configs_built_from(settings),
        discovery_calls(settings.oidc_issuer),
        in_memory_stores(),
        pages.sign_in,
        security_headers=SecurityHeadersPolicy(content_security_policy=default_content_security_policy()),
    )
    application.include_router(create_router(pages, database, pod))
    application.add_exception_handler(HTTPException, unknown_address_handler(pages))
    auth.install(application, bearer=None, people=None)
    return application


@pytest.fixture
def client(application):
    return TestClient(application, base_url=TEST_PUBLIC_ORIGIN)


class TestHealthEndpoint:
    def test_answers_200_while_the_database_is_ready(self, client):
        response = client.get(HEALTH_PATH)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_answers_503_with_nothing_but_the_status_while_the_database_is_not_ready(self, client, database):
        database.ready = False

        response = client.get(HEALTH_PATH)

        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}

    def test_follows_the_database_from_one_probe_to_the_next(self, client, database):
        answers = []
        for ready in (True, False, True):
            database.ready = ready
            answers.append(client.get(HEALTH_PATH).status_code)

        assert answers == [200, 503, 200]

    def test_a_head_probe_answers_503_while_the_database_is_not_ready(self, client, database):
        database.ready = False

        assert client.head(HEALTH_PATH).status_code == 503


class TestLivenessEndpoint:
    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @pytest.mark.parametrize("database_ready", [True, False], ids=["database-up", "database-down"])
    def test_answers_200_without_a_redirect_whatever_the_database_does(
        self, application, database, method, database_ready
    ):
        database.ready = database_ready

        response = TestClient(application, follow_redirects=False).request(method, HEALTH_LIVE_PATH)

        assert response.status_code == 200

    def test_readiness_stays_the_database_check_while_the_pod_is_dead(self, client, pod):
        pod.alive = False

        assert client.get(HEALTH_PATH).status_code == 200


class TestHomePage:
    def test_answers_the_page_builds_shell_with_its_etag(self, client):
        response = client.get(HOME_PATH)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert response.content == served_shell("de")
        assert re.fullmatch(r'"[0-9a-f]{64}"', response.headers["etag"])


class TestAppAssets:
    @pytest.mark.parametrize(("asset", "content_type"), [("immutable/x.js", "javascript"), ("version.json", "json")])
    def test_serves_the_build_files_under_the_app_path(self, client, asset, content_type):
        response = client.get(f"{APP_ASSET_PATH}/{asset}")
        assert response.status_code == 200
        assert content_type in response.headers["content-type"]


class TestRootFiles:
    @pytest.fixture
    def ungated_client(self, database, pod):
        application = FastAPI()
        application.include_router(create_router(fixture_pages(), database, pod))
        return TestClient(application)

    @pytest.mark.parametrize(
        ("path", "content_type"),
        [
            (MANIFEST_PATH, "application/manifest+json"),
            ("/icon-192.png", "image/png"),
            ("/icon-512.png", "image/png"),
            (SERVICE_WORKER_PATH, "text/javascript; charset=utf-8"),
        ],
    )
    def test_serves_each_root_file_with_its_type_and_has_it_revalidated(self, ungated_client, path, content_type):
        response = ungated_client.get(path)

        assert response.status_code == 200
        assert response.headers["content-type"] == content_type
        assert response.headers["cache-control"] == "no-cache"

    @pytest.mark.parametrize("file", ["manifest.webmanifest", "service-worker.js"])
    def test_a_page_build_without_a_root_file_is_refused_and_names_it(self, tmp_path, file):
        build = tmp_path / "build"
        shutil.copytree(FIXTURE_DIRECTORY, build)
        (build / file).unlink()

        with pytest.raises(PageBuildRefusedError, match=re.escape(file)):
            load_built_pages(build)

    def test_a_page_build_with_the_root_files_but_without_the_shell_is_refused_and_names_the_build_command(
        self, tmp_path
    ):
        build = tmp_path / "build"
        shutil.copytree(FIXTURE_DIRECTORY, build)
        (build / "index.html").unlink()

        with pytest.raises(PageBuildRefusedError, match=r"index\.html.*make frontend"):
            load_built_pages(build)


class TestHeadRequests:
    @pytest.mark.parametrize("path", [HOME_PATH, HEALTH_PATH])
    def test_head_answers_ok(self, client, path):
        assert client.head(path).status_code == 200


class TestUnknownAddress:
    HTML: ClassVar[dict[str, str]] = {"Accept": "text/html,application/xhtml+xml"}

    def test_a_page_request_gets_the_shell_with_404(self, client):
        response = client.get("/no-such-page", headers=self.HTML)

        assert response.status_code == 404
        assert response.headers["content-type"].startswith("text/html")
        assert {"accept-language", "cookie"} <= {token.strip().lower() for token in response.headers["vary"].split(",")}
        assert response.content == client.get(HOME_PATH).content

    def test_a_head_request_gets_the_404_with_the_shell_headers(self, client):
        response = client.head("/no-such-page", headers=self.HTML)

        assert response.status_code == 404
        assert response.headers["content-type"].startswith("text/html")
        assert {"accept-language", "cookie"} <= {token.strip().lower() for token in response.headers["vary"].split(",")}
        assert int(response.headers["content-length"]) == len(client.get(HOME_PATH).content)

    def test_a_page_request_keeps_the_405_of_a_known_post_only_address(self, application, client):
        @application.post("/post-only")
        async def post_only() -> None: ...

        response = client.get("/post-only", headers=self.HTML)

        assert response.status_code == 405
        assert response.json() == {"detail": "Method Not Allowed"}

    def test_the_shell_comes_in_the_language_of_the_request(self, client):
        german = client.get("/no-such-page", headers={**self.HTML, "Accept-Language": "de"})
        english = client.get("/no-such-page", headers={**self.HTML, "Accept-Language": "en"})

        assert b'lang="de"' in german.content
        assert b'lang="en"' in english.content

    @pytest.mark.parametrize("path", ["/api/no-such-thing", "/mcp/x", "/health/x", f"{APP_ASSET_PATH}/no-such-file"])
    def test_a_machine_path_keeps_its_plain_404(self, client, path):
        response = client.get(path, headers=self.HTML)

        assert response.status_code == 404
        assert not response.headers["content-type"].startswith("text/html")

    def test_a_request_not_asking_for_a_page_keeps_the_json_404(self, client):
        response = client.get("/no-such-page", headers={"Accept": "application/json"})

        assert response.status_code == 404
        assert response.json() == {"detail": "Not Found"}

    def test_a_post_to_an_unknown_address_keeps_the_json_404(self, client):
        response = client.post("/no-such-page", headers={**self.HTML, "origin": TEST_PUBLIC_ORIGIN})

        assert response.status_code == 404
        assert response.json() == {"detail": "Not Found"}
