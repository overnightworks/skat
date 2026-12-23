import logging
import secrets
import signal

import logline
import logline.testing
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption,
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from logline import Outcome
from pydantic import ValidationError
from sqlalchemy import inspect
from sqlalchemy.engine import make_url

from skat.host.main import (
    StreamsEndingServer,
    create_database_engine,
    main,
    serve,
    streams_ending_server,
    uvicorn_options,
)
from skat.store import migrate as migrate_module
from skat.store.migrate import RevisionNotServedError, create_store_engine, migrate
from skat.store.rule_sets import PostgresRuleSets
from skat.web.constants import LOGIN_PATH
from skat.web.look_manifests import LOOK_MANIFESTS_FILE
from skat.web.secret_files import StartRefusedError
from skat.web.settings import DatabaseSettings
from tests.e2e.support.server import SERVER_STOP_TIMEOUT_SECONDS
from tests.support.migrations import head_revision, revision_before_head, serve_only, upgrade_to
from tests.support.page_build import FIXTURE_DIRECTORY, fixture_build_with_looks
from tests.support.pods import without_password
from tests.support.sign_in_settings import throwaway_web_push_key
from tests.support.skat_issuer import discovery_calls


class ServerRecorder:
    """Stands in for the server runner and keeps what it was asked to run."""

    def __init__(self) -> None:
        self.runs: list[dict[str, object]] = []

    def __call__(self, app, **options) -> None:
        self.runs.append({"app": app, **options})


def start_serving(run_server, build_directory=FIXTURE_DIRECTORY) -> None:
    """`skat serve` as the tests' environment configures it, its issuer's discovery answered by a fake."""
    main(["serve"], run_server=run_server, build_directory=build_directory, issuer_calls=discovery_calls())


@pytest.fixture(autouse=True)
def every_health_ask_probes_and_awaits_it(monkeypatch):
    monkeypatch.setattr(migrate_module, "READINESS_REUSE_SECONDS", 0)
    monkeypatch.setattr(migrate_module, "READINESS_PATIENCE_SECONDS", 60)


@pytest.fixture(autouse=True)
def logging_restored_after_main():
    """Gives back the logging state that `main` configures."""
    with logline.testing.configured("skat"):
        yield


def private_pem(key, form=PrivateFormat.PKCS8, encryption=None):
    return key.private_bytes(Encoding.PEM, form, NoEncryption() if encryption is None else encryption).decode()


def p256_key():
    return ec.generate_private_key(ec.SECP256R1())


def public_pem():
    return p256_key().public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode()


# Every file that holds no key Skat can sign with, by what is wrong with it.
UNUSABLE_WEB_PUSH_KEYS = {
    "no PEM": lambda: secrets.token_urlsafe(48),
    "a damaged key": lambda: throwaway_web_push_key()[:120] + "\n-----END PRIVATE KEY-----\n",
    "another curve": lambda: private_pem(ec.generate_private_key(ec.SECP384R1())),
    "RSA": lambda: private_pem(rsa.generate_private_key(public_exponent=65537, key_size=2048)),
    "the older EC form": lambda: private_pem(p256_key(), PrivateFormat.TraditionalOpenSSL),
    "encrypted": lambda: private_pem(p256_key(), encryption=BestAvailableEncryption(b"passphrase-of-the-test")),
    "a public key": public_pem,
}


@pytest.fixture
def server() -> ServerRecorder:
    return ServerRecorder()


@pytest.fixture
def configured_environment(sign_in_settings, monkeypatch, tmp_path):
    def configure(database_url: str | None = None, **overrides: object) -> None:
        if database_url is not None:
            overrides["database_url"] = without_password(database_url)
        for name, value in sign_in_settings(**overrides).environment.items():
            monkeypatch.setenv(name, value)

    return configure


@pytest.mark.postgres
class TestMain:
    def test_starts_server_with_configured_host_and_port(self, server, configured_environment, database_url):
        configured_environment(database_url, host="127.0.0.1", port=9090)
        start_serving(server)
        assert [(run["host"], run["port"]) for run in server.runs] == [("127.0.0.1", 9090)]

    @pytest.mark.redis
    def test_writes_each_request_of_the_served_app_as_one_json_line_of_the_skat_service(
        self, server, configured_environment, database_url, redis_url, capsys
    ):
        configured_environment(database_url, redis_url=redis_url)
        start_serving(server)

        TestClient(server.runs[0]["app"]).get(LOGIN_PATH)

        request_lines = logline.testing.LogStream(capsys.readouterr().out).request_lines()
        assert [(line["service"], line["status"]) for line in request_lines] == [("skat", 200)]

    @pytest.mark.redis
    def test_writes_a_started_and_a_stopped_line_around_the_serve_and_one_ready_line_when_the_app_is_served(
        self, server, configured_environment, database_url, redis_url, capsys
    ):
        configured_environment(database_url, redis_url=redis_url)
        start_serving(server)
        with TestClient(server.runs[0]["app"]):
            pass

        events = [line["event"] for line in logline.testing.parse_lines(capsys.readouterr().out)]
        assert [event for event in events if event.startswith("process.")] == [
            "process.started",
            "process.stopped",
            "process.ready",
        ]

    def test_a_sigterm_while_serving_writes_the_stopped_line_and_then_ends_the_process_by_that_signal(
        self, configured_environment, database_url, monkeypatch, capsys
    ):
        configured_environment(database_url)
        written_when_the_process_ends: list[str] = []
        dispositions_when_the_process_ends: list[object] = []

        def end_process_by(signal_number: int) -> None:
            written_when_the_process_ends.append(capsys.readouterr().out)
            dispositions_when_the_process_ends.append(signal.getsignal(signal_number))

        def serve_until_sigterm(_app, **_options) -> None:
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

        monkeypatch.setattr(signal, "raise_signal", end_process_by)

        start_serving(serve_until_sigterm)

        (written,) = written_when_the_process_ends
        lines = logline.testing.parse_lines(written)
        assert [line["event"] for line in lines if str(line["event"]).startswith("process.")] == [
            "process.started",
            "process.stopped",
        ]
        assert dispositions_when_the_process_ends == [signal.SIG_DFL]

    def test_refuses_to_start_without_the_page_build_and_names_the_build_command(
        self, server, configured_environment, database_url, tmp_path
    ):
        configured_environment(database_url)

        with pytest.raises(StartRefusedError, match="make frontend"):
            start_serving(server, tmp_path / "build")

        assert server.runs == []

    @pytest.mark.parametrize("text", [None, "not json"], ids=["a_missing_looks_file", "a_malformed_looks_file"])
    def test_refuses_to_start_on_a_page_build_whose_looks_file_is_missing_or_malformed_and_names_the_build_command(
        self, server, configured_environment, database_url, tmp_path, text
    ):
        configured_environment(database_url)

        with pytest.raises(StartRefusedError, match=f"{LOOK_MANIFESTS_FILE}.*make frontend"):
            start_serving(server, fixture_build_with_looks(tmp_path, text))

        assert server.runs == []

    def test_the_served_app_answers_its_health_probe_from_the_revisions_the_database_serves(
        self, server, configured_environment, database_url
    ):
        configured_environment(database_url)
        start_serving(server)
        probe = TestClient(server.runs[0]["app"])
        engine = create_store_engine(database_url)
        before = probe.get("/health").status_code

        serve_only(engine, "older")
        stale = probe.get("/health").status_code
        serve_only(engine, "older", head_revision())
        beside_another = probe.get("/health").status_code

        engine.dispose()
        assert (before, stale, beside_another) == (200, 503, 200)

    @pytest.mark.parametrize("fault", ["refuses", "stalls"])
    def test_the_served_app_answers_503_while_the_database_cannot_be_reached_and_200_when_it_can_again(
        self, server, configured_environment, database_url, relay_in_front_of, monkeypatch, fault
    ):
        monkeypatch.setattr(migrate_module, "HEALTH_DEADLINE_SECONDS", 1)
        relay = relay_in_front_of(database_url)
        configured_environment(relay.url)
        start_serving(server)
        probe = TestClient(server.runs[0]["app"])
        before = probe.get("/health").status_code

        {"refuses": relay.refuse, "stalls": relay.stall}[fault]()
        faulty = probe.get("/health").status_code
        relay.forward()
        after = probe.get("/health").status_code

        assert (before, faulty, after) == (200, 503, 200)

    def test_the_served_app_answers_503_while_the_database_is_one_migration_behind_until_it_is_migrated(
        self, server, configured_environment, database_url, unmigrated_database_url, relay_in_front_of
    ):
        engine_one_behind = create_store_engine(unmigrated_database_url)
        upgrade_to(engine_one_behind, revision_before_head())
        relay = relay_in_front_of(database_url)
        configured_environment(relay.url)
        start_serving(server)
        probe = TestClient(server.runs[0]["app"])
        before = probe.get("/health").status_code

        relay.serve_as(make_url(database_url).database, make_url(unmigrated_database_url).database)
        behind = probe.get("/health").status_code
        migrate(engine_one_behind)
        migrated = probe.get("/health").status_code

        engine_one_behind.dispose()
        assert (before, behind, migrated) == (200, 503, 200)

    def test_refuses_to_serve_a_database_that_does_not_serve_its_revision_and_starts_nothing(
        self, server, configured_environment, unmigrated_database_url
    ):
        configured_environment(unmigrated_database_url)

        with pytest.raises(RevisionNotServedError, match="skat migrate"):
            start_serving(server)

        assert server.runs == []

    @pytest.mark.parametrize("state", ["missing", "a directory", "empty"])
    def test_refuses_to_serve_when_the_database_password_file_cannot_be_read_naming_the_setting_and_not_the_path(
        self, server, configured_environment, tmp_path, state
    ):
        password_file = {
            "missing": tmp_path / "missing-file",
            "a directory": tmp_path,
            "empty": tmp_path / "empty-file",
        }[state]
        if state == "empty":
            password_file.write_text("")
        configured_environment(database_password_file=password_file)

        with pytest.raises(StartRefusedError, match="database_password_file") as refusal:
            start_serving(server)

        assert str(password_file) not in str(refusal.value)
        assert server.runs == []

    @pytest.mark.parametrize("state", ["missing", "a directory", "empty", *UNUSABLE_WEB_PUSH_KEYS])
    def test_refuses_to_serve_without_a_key_it_can_sign_pushes_with_naming_the_setting_and_none_of_the_content(
        self, server, configured_environment, tmp_path, capsys, state
    ):
        key_file = {"missing": tmp_path / "missing-file", "a directory": tmp_path}.get(state, tmp_path / "key-file")
        content = UNUSABLE_WEB_PUSH_KEYS.get(state, str)()
        if state not in {"missing", "a directory"}:
            key_file.write_text(content)
        configured_environment(web_push_key_file=key_file)

        with pytest.raises(StartRefusedError, match="web_push_key_file") as refusal:
            start_serving(server)

        output = capsys.readouterr()
        said = str(refusal.value) + output.out + output.err
        assert [line for line in [str(key_file), *content.splitlines()] if line in said] == []
        assert server.runs == []

    def test_starts_on_a_key_file_of_several_lines_without_a_final_newline(
        self, server, configured_environment, database_url, tmp_path
    ):
        key_file = tmp_path / "key-file"
        key_file.write_text(throwaway_web_push_key().removesuffix("\n"))
        configured_environment(database_url, web_push_key_file=key_file)

        start_serving(server)

        assert len(server.runs) == 1

    @pytest.mark.parametrize("password", ["a-b_c", "-_", "p@ss/w:rd?#%"])
    def test_builds_the_engine_on_the_database_url_with_the_password_from_its_file_whatever_its_characters(
        self, sign_in_settings, database_url, tmp_path, password
    ):
        password_file = tmp_path / "password-of-the-test"
        password_file.write_text(password + "\n")
        settings = sign_in_settings(
            database_url=without_password(database_url), database_password_file=password_file
        ).settings

        url = create_database_engine(settings).url

        expected = make_url(database_url)
        assert (url.password, url.host, url.port, url.username, url.database) == (
            password,
            expected.host,
            expected.port,
            expected.username,
            expected.database,
        )

    def test_logs_and_prints_no_part_of_the_database_password_on_a_start(
        self, server, configured_environment, database_url, tmp_path, capsys, caplog
    ):
        password = "password-in-its-own-file"
        password_file = tmp_path / "password-of-the-test"
        password_file.write_text(password + "\n")
        configured_environment(database_url, database_password_file=password_file)
        caplog.set_level(logging.DEBUG)

        start_serving(server)

        output = capsys.readouterr()
        assert password not in output.out + output.err + caplog.text

    @pytest.mark.parametrize("arguments", [[], ["frobnicate"]])
    def test_refuses_without_the_serve_command_and_starts_nothing(self, server, arguments, capsys):
        with pytest.raises(SystemExit) as refusal:
            main(arguments, run_server=server, build_directory=FIXTURE_DIRECTORY)
        assert refusal.value.code != 0
        assert "serve" in capsys.readouterr().err
        assert server.runs == []


@pytest.mark.postgres
class TestMigrate:
    @pytest.fixture
    def only_the_database_setting(self, monkeypatch, tmp_path, unmigrated_database_url):
        password_file = tmp_path / "password-of-the-test"
        password_file.write_text("password-of-the-test\n")
        monkeypatch.setenv("SKAT_DATABASE_URL", without_password(unmigrated_database_url))
        monkeypatch.setenv("SKAT_DATABASE_PASSWORD_FILE", str(password_file))
        return unmigrated_database_url

    def test_builds_the_migrate_engine_on_the_database_url_with_the_password_from_its_file(
        self, only_the_database_setting
    ):
        url = create_database_engine(DatabaseSettings()).url

        assert url.password == "password-of-the-test"
        assert url.database == make_url(only_the_database_setting).database

    def test_migrates_with_no_other_setting_and_no_page_build(self, only_the_database_setting):
        main(["migrate"])

        engine = create_store_engine(only_the_database_setting)
        assert {"tables", "chairs", "receipts"} <= set(inspect(engine).get_table_names())
        engine.dispose()

    def test_writes_the_migration_as_one_timed_line_between_the_start_and_the_stop(
        self, only_the_database_setting, capsys
    ):
        main(["migrate"])

        logs = logline.testing.LogStream(capsys.readouterr().out)
        assert [line["event"] for line in logs.all(logger_prefix="skat.")] == [
            "process.started",
            "migration.ended",
            "process.stopped",
        ]
        (migration,) = logs.events("migration.ended")
        assert (migration["outcome"], migration["duration_ms"] >= 0) == (Outcome.OK, True)

    def test_hands_the_operator_account_setting_to_the_migration(self, only_the_database_setting, monkeypatch):
        operator_account_id = f"account-{secrets.token_hex(8)}"
        monkeypatch.setenv("SKAT_OPERATOR_ACCOUNT_ID", operator_account_id)

        main(["migrate"])

        engine = create_store_engine(only_the_database_setting)
        with PostgresRuleSets(engine).begin() as transaction:
            assert [rule_set.name for rule_set in transaction.sets_of(operator_account_id)] == ["Felix"]
        engine.dispose()

    def test_leaves_a_database_that_serve_then_accepts(self, only_the_database_setting, server, configured_environment):
        main(["migrate"])
        main(["migrate"])
        configured_environment(only_the_database_setting)

        start_serving(server)

        assert len(server.runs) == 1


class TestRefusedDatabaseSettings:
    @pytest.mark.parametrize("command", ["serve", "migrate"])
    def test_refuses_a_database_url_with_a_password_naming_the_setting_and_echoing_neither(
        self, command, configured_environment, monkeypatch
    ):
        password = "pw-of-the-test_1"
        url = f"postgresql://skat:{password}@postgres/skat"
        configured_environment()
        monkeypatch.setenv("SKAT_DATABASE_URL", url)

        with pytest.raises(ValidationError, match="database_url") as refusal:
            main([command], build_directory=FIXTURE_DIRECTORY)

        assert password not in str(refusal.value)
        assert url not in str(refusal.value)

    @pytest.mark.parametrize("command", ["serve", "migrate"])
    def test_refuses_when_only_the_retired_database_url_file_is_set(
        self, command, configured_environment, monkeypatch, tmp_path
    ):
        configured_environment()
        monkeypatch.delenv("SKAT_DATABASE_URL")
        monkeypatch.setenv("SKAT_DATABASE_URL_FILE", str(tmp_path / "database-url"))

        with pytest.raises(ValidationError, match="database_url"):
            main([command], build_directory=FIXTURE_DIRECTORY)


class TestUvicornOptions:
    def test_leaves_the_client_address_to_the_trusted_proxy_setting(self, sign_in_settings):
        assert uvicorn_options(sign_in_settings().settings)["proxy_headers"] is False

    def test_cancels_open_streams_before_the_end_to_end_server_gives_up_waiting(self, sign_in_settings):
        timeout = uvicorn_options(sign_in_settings().settings)["timeout_graceful_shutdown"]

        assert 0 < timeout < SERVER_STOP_TIMEOUT_SECONDS

    def test_serves_over_the_tls_files_it_is_given(self, sign_in_settings):
        app = FastAPI()
        app.state.stop_streams = lambda: None

        options = uvicorn_options(sign_in_settings().settings)
        options["ssl_keyfile"] = "key.pem"
        options["ssl_certfile"] = "certificate.pem"

        server = streams_ending_server(app, **options)

        assert (server.config.ssl_keyfile, server.config.ssl_certfile) == ("key.pem", "certificate.pem")

    def test_serves_until_told_to_stop_and_ends_the_streams_on_the_way_out(self, sign_in_settings, monkeypatch):
        app = FastAPI()
        streams_stopped = []
        app.state.stop_streams = lambda: streams_stopped.append(True)
        start = StreamsEndingServer.startup

        async def start_and_request_exit(self, sockets=None):
            await start(self, sockets)
            self.should_exit = True

        monkeypatch.setattr(StreamsEndingServer, "startup", start_and_request_exit)
        options = uvicorn_options(sign_in_settings().settings)
        options["port"] = 0

        serve(app, **options)

        assert streams_stopped == [True]


class TestRefusedRedisSetting:
    def test_refuses_to_serve_without_the_redis_url_naming_the_setting_and_starts_nothing(
        self, server, configured_environment, monkeypatch
    ):
        configured_environment()
        monkeypatch.delenv("SKAT_REDIS_URL")

        with pytest.raises(ValidationError, match="redis_url"):
            start_serving(server)

        assert server.runs == []
