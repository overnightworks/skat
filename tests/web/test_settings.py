import os
import secrets
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from skat.web.constants import DEFAULT_HOST, DEFAULT_PORT
from skat.web.settings import (
    DEFAULT_EMPTY_TABLE_SECONDS,
    DEFAULT_ENDED_TABLE_DAYS,
    DEFAULT_PAUSED_TABLE_DAYS,
    DEFAULT_STREAMS_PER_ACCOUNT,
    HIGHEST_TABLE_DAYS,
    ServerSettings,
)
from tests.support.sign_in_settings import (
    ADMIN_GROUP,
    PEOPLE_CLIENT_ID,
    PEOPLE_ENVIRONMENT,
    REALM_ENVIRONMENT,
    TEST_REALM,
)

pytestmark = pytest.mark.integration

REQUIRED_SIGN_IN_SETTINGS = [
    "oidc_issuer",
    "oidc_client_secret_file",
    "public_origin",
    "session_secret_file",
    "database_url",
    "database_password_file",
    "redis_url",
    "web_push_key_file",
]


class TestServerSettings:
    def test_unset_settings_take_the_default_listen_address_and_no_trusted_proxies(self, sign_in_settings):
        settings = sign_in_settings().settings
        assert settings.host == DEFAULT_HOST
        assert settings.port == DEFAULT_PORT
        assert settings.trusted_proxies == ""
        assert settings.call_origin is None
        assert settings.empty_table_seconds == DEFAULT_EMPTY_TABLE_SECONDS
        assert settings.paused_table_days == DEFAULT_PAUSED_TABLE_DAYS
        assert settings.ended_table_days == DEFAULT_ENDED_TABLE_DAYS
        assert settings.streams_per_account == DEFAULT_STREAMS_PER_ACCOUNT

    def test_each_setting_is_read_from_its_skat_environment_variable(self, sign_in_settings):
        sign_in = sign_in_settings()
        env = {
            **sign_in.environment,
            "SKAT_HOST": "127.0.0.1",
            "SKAT_PORT": "9090",
            "SKAT_TRUSTED_PROXIES": "10.0.0.0/8,127.0.0.1",
            "SKAT_CALL_ORIGIN": "https://call.test.invalid",
            "SKAT_CHAIR_HOLD_SECONDS": "90.5",
            "SKAT_EMPTY_TABLE_SECONDS": "42",
            "SKAT_PAUSED_TABLE_DAYS": "30",
            "SKAT_ENDED_TABLE_DAYS": "14",
            "SKAT_STREAMS_PER_ACCOUNT": "3",
            "SKAT_REDIS_URL": "redis://redis.test.invalid:6380/3",
        }
        with patch.dict(os.environ, env):
            settings = ServerSettings()
            assert settings.host == "127.0.0.1"
            assert settings.port == 9090
            assert settings.realm == TEST_REALM
            assert settings.trusted_proxies == "10.0.0.0/8,127.0.0.1"
            assert settings.call_origin == "https://call.test.invalid"
            assert settings.chair_hold_seconds == 90.5
            assert settings.empty_table_seconds == 42
            assert settings.paused_table_days == 30
            assert settings.ended_table_days == 14
            assert settings.streams_per_account == 3
            assert settings.redis_url == "redis://redis.test.invalid:6380/3"
            assert settings.oidc_issuer == sign_in.settings.oidc_issuer
            assert settings.public_origin == sign_in.settings.public_origin
            assert settings.oidc_client_secret_file == sign_in.settings.oidc_client_secret_file
            assert settings.session_secret_file == sign_in.settings.session_secret_file
            assert settings.database_url == sign_in.settings.database_url
            assert settings.database_password_file == sign_in.settings.database_password_file

    def test_a_set_skat_realm_variable_is_no_source_of_the_realm(self, sign_in_settings):
        environment = {**sign_in_settings().environment, "SKAT_REALM": '{"client_id": "other"}'}
        with patch.dict(os.environ, environment, clear=True):
            assert ServerSettings().realm == TEST_REALM

    @pytest.mark.parametrize("key", REALM_ENVIRONMENT)
    def test_missing_realm_value_stops_the_start_by_its_key_even_with_its_bare_name_set(self, sign_in_settings, key):
        environment = sign_in_settings().environment
        environment = {**environment, key.removeprefix("REALM_"): environment[key]}
        del environment[key]
        with patch.dict(os.environ, environment, clear=True), pytest.raises(ValidationError, match=key):
            ServerSettings()

    @pytest.mark.parametrize("key", ["REALM_LOGIN_GROUP", "REALM_MCP_GROUP", "REALM_AGENT_GROUP", "REALM_ADMIN_GROUP"])
    @pytest.mark.parametrize(
        "value", ["apps/no-leading-slash", "/apps//empty-segment", "/apps/ padded", "/apps\u2028x"]
    )
    def test_malformed_realm_group_stops_the_start_by_its_key_and_never_by_value(self, sign_in_settings, key, value):
        environment = {**sign_in_settings().environment, key: value}
        with patch.dict(os.environ, environment, clear=True), pytest.raises(ValidationError, match=key) as refusal:
            ServerSettings()
        assert value not in str(refusal.value)

    @pytest.mark.parametrize(
        "people",
        [
            {},
            {"REALM_ADMIN_GROUP": "", "REALM_PEOPLE_CLIENT_ID": ""},
            {"ADMIN_GROUP": ADMIN_GROUP, "PEOPLE_CLIENT_ID": PEOPLE_CLIENT_ID},
        ],
        ids=["absent", "empty", "set under their bare names alone"],
    )
    def test_the_admin_group_and_the_people_client_are_unset_without_a_value_under_their_keys(
        self, sign_in_settings, people
    ):
        with patch.dict(os.environ, {**sign_in_settings().environment, **people}, clear=True):
            realm = ServerSettings().realm

        assert (realm.admin_group, realm.people_client_id) == (None, None)

    def test_the_admin_group_and_the_people_client_are_read_from_their_keys(self, sign_in_settings):
        with patch.dict(os.environ, {**sign_in_settings().environment, **PEOPLE_ENVIRONMENT}, clear=True):
            realm = ServerSettings().realm

        assert (str(realm.admin_group), realm.people_client_id) == (ADMIN_GROUP, PEOPLE_CLIENT_ID)

    @pytest.mark.parametrize("value", [" ", "a\nb", "\t"])
    def test_a_people_client_without_a_visible_character_or_with_a_control_character_is_refused_by_its_key(
        self, sign_in_settings, value
    ):
        environment = {**sign_in_settings().environment, "REALM_PEOPLE_CLIENT_ID": value}
        with (
            patch.dict(os.environ, environment, clear=True),
            pytest.raises(ValidationError, match="REALM_PEOPLE_CLIENT_ID"),
        ):
            ServerSettings()

    @pytest.mark.parametrize("setting", REQUIRED_SIGN_IN_SETTINGS)
    def test_missing_required_sign_in_setting_is_refused_by_name(self, sign_in_settings, setting):
        with pytest.raises(ValidationError, match=setting):
            sign_in_settings(**{setting: None})

    @pytest.mark.parametrize(
        ("setting", "value"),
        [
            ("oidc_issuer", "https://issuer.test.invalid/realms/test/"),
            ("oidc_client_secret_file", "relative/client-secret"),
            ("session_secret_file", "relative/session-secret"),
            ("database_password_file", "relative/database-password"),
            ("web_push_key_file", "relative/web-push-key"),
        ],
    )
    def test_malformed_sign_in_setting_is_refused_by_name_and_never_by_value(self, sign_in_settings, setting, value):
        with pytest.raises(ValidationError, match=setting) as refusal:
            sign_in_settings(**{setting: value})
        assert value not in str(refusal.value)

    @pytest.mark.parametrize("setting", ["call_origin", "public_origin"])
    @pytest.mark.parametrize(
        "value",
        [
            "http://host.example",
            "https://host.example/",
            "https://host.example/path",
            "https://host.example?x=1",
            "https://host.example#f",
            "https://user@host.example",
            "*",
            "https://*.host.example",
            "host.example",
            "https://",
            "https://Host.example",
            "https://host.example.",
            "https://host.example:443",
            "https://host.example:",
            "https://h\u00f3st.example",
            "https://host.example;x",
            "https://host .example",
            "https://host.example:99999",
            "https://host.example:65536",
            "https://host.example:8\u0664\u0664\u0663",
            "https://host.example:1\uff10",
            "https://127.1:8443",
            "https://127.0.0.256",
            "https://127.000.0.1",
            "https://1.2.3.4.5",
            "https://2130706433",
            "https://0x7f000001",
            "https://127.0.0.0x1",
            "https://0x",
            "https://host.0x1",
            "https://0x7f000001:8443",
        ],
    )
    def test_an_origin_setting_not_written_as_the_browser_writes_it_is_refused_by_name_and_never_by_value(
        self, sign_in_settings, setting, value
    ):
        with pytest.raises(ValidationError, match=setting) as refusal:
            sign_in_settings(**{setting: value})
        assert "input_value" not in str(refusal.value)

    @pytest.mark.parametrize("setting", ["call_origin", "public_origin"])
    @pytest.mark.parametrize(
        "origin",
        [
            "https://hopin.hallucinai.de",
            "https://hopin.drive.localhost:8443",
            "https://127.0.0.1:65535",
            "https://host1.example",
        ],
    )
    def test_an_origin_written_as_the_browser_writes_it_is_kept_verbatim(self, sign_in_settings, setting, origin):
        assert getattr(sign_in_settings(**{setting: origin}).settings, setting) == origin

    def test_an_empty_call_origin_counts_as_unset(self, sign_in_settings):
        assert sign_in_settings(call_origin="").settings.call_origin is None

    def test_the_operator_account_is_unset_by_default_and_when_empty(self, sign_in_settings):
        assert sign_in_settings().settings.operator_account_id is None
        assert sign_in_settings(operator_account_id="").settings.operator_account_id is None

    def test_the_operator_account_is_kept_verbatim(self, sign_in_settings):
        account_id = f"account {secrets.token_hex(4)}"

        assert sign_in_settings(operator_account_id=account_id).settings.operator_account_id == account_id

    @pytest.mark.parametrize("account_id", [" ", "a\nb", "\t"])
    def test_an_operator_account_without_a_visible_character_or_with_a_control_character_is_refused_by_name(
        self, sign_in_settings, account_id
    ):
        with pytest.raises(ValidationError, match="operator_account_id"):
            sign_in_settings(operator_account_id=account_id)

    def test_an_empty_public_origin_is_refused_by_name(self, sign_in_settings):
        with pytest.raises(ValidationError, match="public_origin"):
            sign_in_settings(public_origin="")

    @pytest.mark.parametrize(
        "url",
        [
            "postgresql://skat:pw-of-the-test_1@postgres/skat",
            "postgresql://skat@postgres/skat?password=pw-of-the-test_1",
            "postgresql://skat@postgres/skat?host=evil.invalid",
            "postgresql://skat@postgres/skat?user=evil",
            "postgresql://skat@postgres/skat?dbname=other",
            "postgresql://skat@postgres/skat?port=1",
            "postgresql://skat@postgres/skat?passfile=/tmp/x",
            "postgresql://skat@postgres/skat?passfile=",
            "postgresql://skat@postgres/skat?service=x",
            "postgresql://skat@postgres/skat?sslpassword=pw-of-the-test_1",
            "postgresql://skat@postgres/skat?",
            "postgresql://skat@postgres/skat?&",
            "postgresql://sk?at@postgres/skat",
            "postgresql://skat@postgres/skat?\n",
            "postgresql://skat:pw-of-the-test_1@postgres\uff0f/skat",
            "mysql://skat@postgres/skat",
            "not-a-url-pw-of-the-test_1",
            "postgresql://@postgres/skat",
            "postgresql://postgres/skat",
            "postgresql://skat@/skat",
            "postgresql://skat@postgres",
            "postgresql://skat@postgres/",
            "postgresql://a@b:/x@host/db",
            "postgresql://skat:pw-of-the-test_1/skat",
        ],
    )
    def test_database_url_with_a_password_or_query_or_without_host_user_and_database_is_refused_by_name_only(
        self, sign_in_settings, url
    ):
        with pytest.raises(ValidationError, match="database_url") as refusal:
            sign_in_settings(database_url=url)
        assert url not in str(refusal.value)
        assert "pw-of-the-test_1" not in str(refusal.value)

    @pytest.mark.parametrize("url", ["postgresql://skat@postgres/skat", "postgresql://sk%3Fat@postgres/skat"])
    def test_database_url_without_password_or_question_mark_is_kept_verbatim(self, sign_in_settings, url):
        assert sign_in_settings(database_url=url).settings.database_url == url

    @pytest.mark.parametrize(
        "url",
        [
            "redis://:pw-of-the-test_1@redis:6379/0",
            "redis://cache:pw-of-the-test_1@redis:6379/0",
            "redis://cache@redis:6379/0",
            "rediss://:pw-of-the-test_1@redis/0",
            "redis://redis:6379/0?password=pw-of-the-test_1",
            "redis://redis:6379/0?socket_timeout=0",
            "redis://redis:6379/zero",
            "redis://redis:6379/0/extra",
            "redis://redis:port/0",
            "redis:///0",
            "redis://",
            "http://redis:6379/0",
            "unix:///run/redis.sock",
            "not-a-url-pw-of-the-test_1",
        ],
    )
    def test_redis_url_with_credentials_or_query_or_not_naming_a_server_is_refused_by_name_only(
        self, sign_in_settings, url
    ):
        with pytest.raises(ValidationError, match="redis_url") as refusal:
            sign_in_settings(redis_url=url)
        assert url not in str(refusal.value)
        assert "pw-of-the-test_1" not in str(refusal.value)

    @pytest.mark.parametrize(
        "url", ["redis://redis", "redis://redis:6379", "redis://redis:6379/0", "rediss://redis.example:6380/15"]
    )
    def test_redis_url_naming_a_server_without_credentials_is_kept_verbatim(self, sign_in_settings, url):
        assert sign_in_settings(redis_url=url).settings.redis_url == url


@pytest.mark.parametrize("value", [0, -5, "abc", "nan", "inf"])
def test_a_chair_hold_that_is_not_a_positive_number_is_refused_by_name(sign_in_settings, value):
    with pytest.raises(ValidationError, match="chair_hold_seconds"):
        sign_in_settings(chair_hold_seconds=value)


@pytest.mark.parametrize("value", [0, -5, "abc", "1800.5"])
def test_an_empty_table_wait_that_is_not_a_positive_whole_number_is_refused_by_name(sign_in_settings, value):
    with pytest.raises(ValidationError, match="empty_table_seconds"):
        sign_in_settings(empty_table_seconds=value)


@pytest.mark.parametrize("setting", ["paused_table_days", "ended_table_days"])
@pytest.mark.parametrize("value", [0, -5, "abc", "90.5", HIGHEST_TABLE_DAYS + 1])
def test_table_days_that_are_not_a_whole_number_of_days_up_to_the_limit_are_refused_by_name(
    sign_in_settings, setting, value
):
    with pytest.raises(ValidationError, match=setting):
        sign_in_settings(**{setting: value})


@pytest.mark.parametrize("value", [0, -1, "abc", "2.5"])
def test_streams_per_account_that_are_not_a_positive_whole_number_are_refused_by_name(sign_in_settings, value):
    with pytest.raises(ValidationError, match="streams_per_account"):
        sign_in_settings(streams_per_account=value)


@pytest.mark.parametrize("setting", ["paused_table_days", "ended_table_days"])
def test_the_highest_table_days_are_accepted(sign_in_settings, setting):
    assert getattr(sign_in_settings(**{setting: HIGHEST_TABLE_DAYS}).settings, setting) == HIGHEST_TABLE_DAYS
