import pytest
from fastapi.testclient import TestClient
from webauth.config import installed_web_auth_config

from skat.host.app import create_app
from skat.web.call import CALL_ORIGIN_PATH
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import in_memory_tables
from tests.support.in_memory_stores import in_memory_stores, single_pod
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.signed_in import signed_in_member
from tests.support.skat_issuer import discovery_calls

pytestmark = pytest.mark.integration

CALL_ORIGIN = "https://call.test.invalid"


def _client(sign_in_settings, stores, **overrides):
    app = create_app(
        sign_in_settings(**overrides).settings,
        issuer_calls=discovery_calls(),
        page_build=FIXTURE_DIRECTORY,
        tables=in_memory_tables(),
        rule_sets=in_memory_rule_sets(),
        stores=stores,
        **single_pod(),
    )
    return app, TestClient(app, base_url=TEST_PUBLIC_ORIGIN)


@pytest.fixture
def stores():
    return in_memory_stores()


class TestCallOriginRoute:
    @pytest.mark.parametrize(("configured", "expected"), [(CALL_ORIGIN, CALL_ORIGIN), (None, None)])
    def test_answers_the_configured_origin_and_null_when_unset(self, sign_in_settings, stores, configured, expected):
        app, browser = _client(sign_in_settings, stores, call_origin=configured)
        member = signed_in_member(stores, installed_web_auth_config(app))

        answer = browser.get(CALL_ORIGIN_PATH, headers={"cookie": member.session.cookie_header})

        assert (answer.status_code, answer.json()) == (200, {"origin": expected})

    def test_refuses_a_request_without_a_session_and_names_no_origin(self, sign_in_settings, stores):
        _app, browser = _client(sign_in_settings, stores, call_origin=CALL_ORIGIN)

        answer = browser.get(CALL_ORIGIN_PATH, headers={"accept": "application/json"})

        assert answer.status_code == 401
        assert CALL_ORIGIN not in answer.text
