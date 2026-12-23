import secrets
import traceback

import pytest
from webauth.config import WebAuthSettingError, installed_web_auth_config
from webauth.issuer_exchange import ProviderMetadataFetchError
from webauth.oidc import OidcDiscoveryError

from skat.host.app import create_app
from skat.web.secret_files import StartRefusedError
from skat.web.settings import RealmSettings
from skat.web.sign_in import SignInConfigurationError, build_sign_in_configs, setting_refusal
from tests.support.fake_rule_sets import in_memory_rule_sets
from tests.support.fake_tables import in_memory_tables
from tests.support.in_memory_stores import in_memory_stores, in_process_rate_limits, single_pod
from tests.support.page_build import FIXTURE_DIRECTORY
from tests.support.sign_in_settings import PEOPLE_CLIENT_ID, PEOPLE_ENVIRONMENT, REALM_ENVIRONMENT
from tests.support.skat_issuer import SkatIssuer, configs_built_from, discovery_calls

pytestmark = pytest.mark.integration

SECRET_FILE_SETTINGS = ["oidc_client_secret_file", "session_secret_file"]
SESSION_LENGTH_SECONDS = 12 * 60 * 60


def corrupt_secret_file(settings, setting, state, secret_text):
    path = getattr(settings, setting)
    if state == "missing":
        path.unlink()
    elif state == "unreadable":
        path.unlink()
        path.mkdir()
    elif state == "empty":
        path.write_text("")
    elif state == "only a newline":
        path.write_text("\n")
    elif state == "not text":
        path.write_bytes(secret_text.encode() + b"\xff\xfe")


class TestSecretFiles:
    @pytest.mark.parametrize("setting", SECRET_FILE_SETTINGS)
    @pytest.mark.parametrize("state", ["missing", "unreadable", "empty", "only a newline", "not text"])
    def test_a_secret_file_that_cannot_be_used_stops_the_start_without_leaking(
        self, sign_in_settings, capsys, setting, state
    ):
        settings = sign_in_settings().settings
        secret_text = secrets.token_urlsafe(16)
        corrupt_secret_file(settings, setting, state, secret_text)

        with pytest.raises(StartRefusedError, match=setting) as refusal:
            configs_built_from(settings)

        error = refusal.value
        assert error.__cause__ is None
        assert error.__suppress_context__ is True
        rendered = "".join(traceback.format_exception(error))
        assert secret_text not in rendered
        assert str(getattr(settings, setting)) not in rendered
        assert "Errno" not in rendered
        assert capsys.readouterr() == ("", "")

    def test_a_session_secret_of_31_characters_is_refused_naming_its_setting(self, sign_in_settings):
        settings = sign_in_settings().settings
        settings.session_secret_file.write_text(secrets.token_urlsafe(24)[:31])
        with pytest.raises(SignInConfigurationError, match="session_secret_file"):
            configs_built_from(settings)

    def test_a_session_secret_of_32_characters_is_accepted(self, sign_in_settings):
        settings = sign_in_settings().settings
        settings.session_secret_file.write_text(secrets.token_urlsafe(24)[:32])
        configs_built_from(settings)

    def test_the_client_asks_for_the_sign_in_scopes(self, sign_in_settings):
        configs = configs_built_from(sign_in_settings().settings)
        assert configs.oidc_client.scopes == ("openid", "profile", "groups")

    def test_each_secret_loses_one_trailing_newline(self, sign_in_settings):
        sign_in = sign_in_settings()
        configs = configs_built_from(sign_in.settings)
        assert configs.oidc_client.client_secret.get_secret_value() == sign_in.client_secret
        assert configs.web_auth.session_secret.get_secret_value() == sign_in.session_secret

    @pytest.mark.parametrize(
        ("ending", "expected_ending"),
        [
            ("\rinside\n", "\rinside"),
            (" \n", " "),
            ("\n\n", "\n"),
            (" ", " "),
            ("\r\n", "\r"),
        ],
    )
    def test_a_secret_file_keeps_everything_but_its_final_newline(self, sign_in_settings, ending, expected_ending):
        settings = sign_in_settings().settings
        secret = secrets.token_urlsafe(36)
        settings.oidc_client_secret_file.write_bytes((secret + ending).encode())
        settings.session_secret_file.write_bytes((secret + ending).encode())

        configs = configs_built_from(settings)

        expected = secret + expected_ending
        assert configs.oidc_client.client_secret.get_secret_value() == expected
        assert configs.web_auth.session_secret.get_secret_value() == expected

    def test_no_representation_shows_a_secret_or_a_secret_file_path(self, sign_in_settings):
        sign_in = sign_in_settings()
        representations = repr(sign_in) + repr(sign_in.settings)
        for hidden in (
            sign_in.client_secret,
            sign_in.session_secret,
            str(sign_in.settings.oidc_client_secret_file),
            str(sign_in.settings.session_secret_file),
        ):
            assert hidden not in representations


class TestRefusedSettings:
    def test_an_http_issuer_stops_the_start_naming_only_its_setting_and_not_the_value(self, sign_in_settings):
        issuer = "http://issuer.test.invalid/realms/test"
        settings = sign_in_settings(oidc_issuer=issuer).settings
        with pytest.raises(SignInConfigurationError) as refusal:
            configs_built_from(settings)
        message = str(refusal.value)
        assert message.startswith("oidc_issuer is refused: ")
        assert "https" in message
        assert issuer not in message

    def test_a_secret_webauth_refuses_stops_the_start_naming_the_secret_file_setting(self, sign_in_settings):
        settings = sign_in_settings().settings
        settings.session_secret_file.write_text("short")
        with pytest.raises(SignInConfigurationError) as refusal:
            configs_built_from(settings)
        assert str(refusal.value).startswith("session_secret_file is refused: session_secret ")

    @pytest.mark.parametrize(
        ("field", "refused_setting"),
        [
            pytest.param("issuer", "oidc_issuer", id="issuer"),
            pytest.param("redirect_uri", "public_origin", id="redirect uri"),
            pytest.param("post_logout_redirect_uri", "public_origin", id="post logout redirect uri"),
            pytest.param("allowed_hosts_exact", "public_origin", id="allowed hosts"),
            pytest.param("session_secret", "session_secret_file", id="session secret"),
            pytest.param("client_id", "OidcClientConfig", id="field no setting owns names the call"),
        ],
    )
    def test_a_refused_field_names_the_setting_it_comes_from_or_else_the_call(self, field, refused_setting):
        refusal = WebAuthSettingError(field, "breaks a rule")
        error = setting_refusal("OidcClientConfig", refusal)
        assert str(error) == f"{refused_setting} is refused: {field} breaks a rule"


class TestRealmWebauthCannotServe:
    @pytest.mark.parametrize(
        ("realm", "setting"),
        [
            pytest.param(
                {"REALM_PEOPLE_CLIENT_ID": PEOPLE_CLIENT_ID},
                "REALM_PEOPLE_CLIENT_ID",
                id="a people client without an admin group",
            ),
            pytest.param(
                {"REALM_ADMIN_GROUP": "/apps/other/admin"},
                "REALM_ADMIN_GROUP",
                id="an admin group outside the login group",
            ),
            pytest.param(
                {
                    **PEOPLE_ENVIRONMENT,
                    "REALM_LOGIN_GROUP": "/teams/test",
                    "REALM_ADMIN_GROUP": "/teams/test/admin",
                },
                "REALM_LOGIN_GROUP",
                id="a login group that names no app",
            ),
        ],
    )
    def test_stops_the_start_naming_the_setting(self, sign_in_settings, realm, setting):
        settings = sign_in_settings().settings.model_copy(
            update={"realm": RealmSettings.model_validate({**REALM_ENVIRONMENT, **realm})}
        )
        arguments = {
            "page_build": FIXTURE_DIRECTORY,
            "tables": in_memory_tables(),
            "rule_sets": in_memory_rule_sets(),
            "stores": in_memory_stores(),
            "issuer_calls": discovery_calls(settings.oidc_issuer),
            **single_pod(),
        }

        with pytest.raises(SignInConfigurationError, match=f"^{setting} is refused: ") as refusal:
            create_app(settings, **arguments)

        assert [value for value in realm.values() if value in str(refusal.value)] == []


class TestBuiltConfigs:
    def test_the_client_registers_the_callback_and_the_post_logout_page_under_the_public_origin(self, sign_in_settings):
        sign_in = sign_in_settings()
        client = configs_built_from(sign_in.settings).oidc_client
        origin = sign_in.settings.public_origin
        assert client.redirect_uri == f"{origin}/auth/callback"
        assert client.post_logout_redirect_uri == f"{origin}/login"
        assert client.client_id == sign_in.settings.realm.client_id

    def test_the_client_endpoints_are_those_the_issuers_discovery_document_names(self, sign_in_settings):
        sign_in = sign_in_settings()
        endpoints = {
            "authorization_endpoint": "https://login.test.invalid/oauth2/authorize",
            "token_endpoint": "https://login.test.invalid/oauth2/token",
            "jwks_uri": "https://login.test.invalid/oauth2/keys",
            "end_session_endpoint": "https://login.test.invalid/oauth2/logout",
        }
        calls = SkatIssuer(sign_in).serving(**endpoints)
        client = build_sign_in_configs(sign_in.settings, in_process_rate_limits(), calls).oidc_client
        assert client.issuer == sign_in.settings.oidc_issuer
        assert client.authorization_endpoint == endpoints["authorization_endpoint"]
        assert client.token_endpoint == endpoints["token_endpoint"]
        assert client.jwks_url == endpoints["jwks_uri"]
        assert client.end_session_endpoint == endpoints["end_session_endpoint"]

    def test_a_session_lasts_twelve_hours_in_a_secure_lax_cookie(self, sign_in_settings):
        settings = sign_in_settings().settings
        web_auth = installed_web_auth_config(
            create_app(
                settings,
                page_build=FIXTURE_DIRECTORY,
                tables=in_memory_tables(),
                rule_sets=in_memory_rule_sets(),
                stores=in_memory_stores(),
                issuer_calls=discovery_calls(settings.oidc_issuer),
                **single_pod(),
            )
        )
        assert web_auth.session_lifetime.idle_seconds == SESSION_LENGTH_SECONDS
        assert web_auth.session_lifetime.absolute_max_age_seconds == SESSION_LENGTH_SECONDS
        assert web_auth.cookie_samesite == "lax"
        assert web_auth.cookie_secure is True

    def test_only_the_public_origins_host_is_admitted(self, sign_in_settings):
        settings = sign_in_settings(public_origin="https://skat.test.invalid:8443").settings
        web_auth = installed_web_auth_config(
            create_app(
                settings,
                page_build=FIXTURE_DIRECTORY,
                tables=in_memory_tables(),
                rule_sets=in_memory_rule_sets(),
                stores=in_memory_stores(),
                issuer_calls=discovery_calls(settings.oidc_issuer),
                **single_pod(),
            )
        )
        assert web_auth.allowed_hosts_exact == frozenset({"skat.test.invalid:8443"})


class TestDiscoveryAtStart:
    @pytest.mark.parametrize(
        ("document", "error"),
        [
            pytest.param(None, ProviderMetadataFetchError, id="an issuer that cannot be reached"),
            pytest.param({"issuer": "https://other.test.invalid/realms/test"}, OidcDiscoveryError, id="another issuer"),
            pytest.param({"code_challenge_methods_supported": ["plain"]}, OidcDiscoveryError, id="no S256"),
        ],
    )
    def test_a_discovery_webauth_refuses_stops_the_start(self, sign_in_settings, document, error):
        sign_in = sign_in_settings()
        issuer = SkatIssuer(sign_in)
        if document is None:
            issuer.provider_metadata_down = True
            calls = issuer.calls
        else:
            calls = issuer.serving(**document)

        arguments = {
            "page_build": FIXTURE_DIRECTORY,
            "tables": in_memory_tables(),
            "rule_sets": in_memory_rule_sets(),
            "stores": in_memory_stores(),
            "issuer_calls": calls,
            **single_pod(),
        }

        with pytest.raises(error):
            create_app(sign_in.settings, **arguments)
