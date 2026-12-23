"""A browser's push subscription, stored for the signed-in account and removed again through the real routes, and the
push that confirms it, which a service double takes and the device reads.
"""

import secrets
import time
from functools import partial

import pytest
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from logline.testing import captured
from sqlalchemy import select, text

from skat.host.app import WebPush
from skat.host.main import web_push_sender
from skat.store.schema import web_push_subscriptions
from skat.store.web_push_subscriptions import PostgresWebPushSubscriptions
from skat.web.words import text as words
from skat.web_push.sender import PushOutcome
from tests.support.push_service import (
    Device,
    PushService,
    answering,
    base64url,
    point,
    refused_connection,
    silence,
    unforeseen_failure,
)
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.table_rows import WorkInAThread, wait_until_a_session_waits_for_a_lock
from tests.web.support.skat import Skat

pytestmark = pytest.mark.integration

SUBSCRIPTIONS = "/api/web-push/subscriptions"
KEY = "/api/web-push/key"
CHROME_ENDPOINT = "https://fcm.googleapis.com/fcm/send/dev1ce-t0ken"
MAXIMUM_ENDPOINT_LENGTH = 2048


def subscription(endpoint=None, p256dh=None, auth=None, expiration_time=None, device=None):
    """What a browser's `PushSubscription.toJSON()` gives, for a device of its own unless `endpoint` names one."""
    keys = (Device() if device is None else device).keys
    return {
        "endpoint": f"{CHROME_ENDPOINT}-{secrets.token_urlsafe(12)}" if endpoint is None else endpoint,
        "expirationTime": expiration_time,
        "keys": {
            "p256dh": keys["p256dh"] if p256dh is None else p256dh,
            "auth": keys["auth"] if auth is None else auth,
        },
    }


class Devices:
    """The devices of people at one Skat, the push service its sender reaches, and every value they sent, which no log
    line may hold.
    """

    def __init__(self, skat, engine, logs, service, key_file):
        self.key_file = key_file
        self.skat = skat
        self.engine = engine
        self.logs = logs
        self.service = service
        self.sent = []

    def secrets(self):
        """What the devices sent and what Skat made for them: the tokens and the messages."""
        messages = [words(language, "push.confirmation") for language in ("de", "en")]
        return [*self.sent, *(push.token for push in self.service.pushes), *messages]

    def push_lines(self):
        """The one line each send leaves: the subscription it rang and how that ended."""
        return [
            (line["subscription_id"], line["outcome"], line.get("reason"))
            for line in self.logs.events("web_push.ended")
        ]

    def person(self, language=None):
        headers, account = self.skat.member()
        accepted = {} if language is None else {"accept-language": language}
        return {**headers, **accepted, "origin": TEST_PUBLIC_ORIGIN}, account

    def store(self, headers, body):
        self.sent.extend((body["endpoint"], *body["keys"].values()))
        return self.skat.client.put(SUBSCRIPTIONS, json=body, headers=headers)

    def stored(self, headers, body):
        """The id of a subscription that the store accepted."""
        answer = self.store(headers, body)
        assert answer.status_code == 200
        return answer.json()["id"]

    def remove(self, headers, subscription_id):
        return self.skat.client.delete(f"{SUBSCRIPTIONS}/{subscription_id}", headers=headers)

    def removed(self, headers, subscription_id):
        return self.remove(headers, subscription_id).status_code

    def public_key(self, headers):
        return self.skat.client.get(KEY, headers=headers)

    def rows(self):
        with self.engine.connect() as connection:
            return connection.execute(select(web_push_subscriptions)).all()


@pytest.fixture
def devices_with(sign_in_settings, engine):
    """The devices of a Skat whose sender takes these options, and a service that judges by the same clock."""
    sign_in = sign_in_settings()
    key_lines = sign_in.settings.web_push_key_file.read_text().splitlines()[1:-1]
    built = []
    with captured("skat", level="debug") as logs:

        def build(*, clock=time.time, **options):
            service = PushService(sign_in.settings.web_push_key_file, contact=TEST_PUBLIC_ORIGIN, clock=clock)
            sender = web_push_sender(sign_in.settings, transport=service.transport, wall_clock=clock, **options)
            web_push = WebPush(subscriptions=PostgresWebPushSubscriptions(engine), sender=sender)
            skat = Skat(lambda: sign_in, web_push=web_push)
            built.append(Devices(skat, engine, logs, service, sign_in.settings.web_push_key_file))
            return built[-1]

        yield build
    for value in [*key_lines, *(value for devices in built for value in devices.secrets())]:
        logs.assert_no_secret(value)


@pytest.fixture
def devices(devices_with):
    return devices_with()


class TestStoring:
    def test_a_stored_subscription_is_removed_once_and_is_then_unknown(self, devices):
        anna, _ = devices.person()
        subscription_id = devices.stored(anna, subscription())

        assert [devices.removed(anna, subscription_id) for _ in range(2)] == [204, 404]
        assert devices.rows() == []

    def test_the_row_holds_what_the_browser_sent_and_a_line_names_its_id(self, devices):
        anna, account = devices.person(language="en")
        body = subscription()

        subscription_id = devices.stored(anna, body)

        (row,) = devices.rows()
        assert (row.id, row.account_id, row.endpoint, row.p256dh, row.auth, row.language) == (
            subscription_id,
            account.id,
            body["endpoint"],
            body["keys"]["p256dh"],
            body["keys"]["auth"],
            "en",
        )
        assert [line for line in devices.logs.all() if line.get("subscription_id") == subscription_id]

    @pytest.mark.parametrize(
        "body",
        [
            pytest.param(subscription(expiration_time=1_900_000_000_000), id="an expiration time"),
            pytest.param(
                subscription("https://updates.push.services.mozilla.com/wpush/v2/dev1ce"), id="a Firefox address"
            ),
            pytest.param(subscription("https://web.push.apple.com/QGa1b2c3"), id="a Safari address"),
            pytest.param(
                subscription("https://wns2-par02p.notify.windows.com/w/?token=BQYAAAB%2bc3"),
                id="a Windows address with its token in the query",
            ),
            pytest.param(
                subscription(f"{CHROME_ENDPOINT}-".ljust(MAXIMUM_ENDPOINT_LENGTH, "a")),
                id="an address of the greatest length",
            ),
        ],
    )
    def test_accepts_what_a_browser_gives(self, devices, body):
        anna, _ = devices.person()

        devices.stored(anna, body)

        assert [row.endpoint for row in devices.rows()] == [body["endpoint"]]

    def test_an_endpoint_stored_again_keeps_its_id_and_takes_the_new_keys_and_language(self, devices):
        anna, _ = devices.person(language="de")
        endpoint = subscription()["endpoint"]
        first = devices.stored(anna, subscription(endpoint))
        renewed = subscription(endpoint)

        again = devices.stored({**anna, "accept-language": "en"}, renewed)

        (row,) = devices.rows()
        assert (again, row.p256dh, row.auth, row.language) == (
            first,
            renewed["keys"]["p256dh"],
            renewed["keys"]["auth"],
            "en",
        )

    def test_an_endpoint_another_account_stores_goes_to_that_account(self, devices):
        anna, _ = devices.person()
        ben, ben_account = devices.person()
        endpoint = subscription()["endpoint"]
        first = devices.stored(anna, subscription(endpoint))

        taken = devices.stored(ben, subscription(endpoint))

        assert taken == first
        assert [row.account_id for row in devices.rows()] == [ben_account.id]
        assert (devices.removed(anna, first), devices.removed(ben, first)) == (404, 204)

    def test_an_eleventh_device_removes_the_one_longest_not_stored_again(self, devices):
        anna, _ = devices.person()
        ben, _ = devices.person()
        bens = devices.stored(ben, subscription())
        bodies = [subscription() for _ in range(11)]
        ids = [devices.stored(anna, body) for body in bodies[:10]]
        devices.stored(anna, bodies[0])

        ids.append(devices.stored(anna, bodies[10]))

        assert [devices.removed(anna, each) for each in ids] == [204, 404, *[204] * 9]
        assert devices.removed(ben, bens) == 204

    def test_two_devices_stored_at_once_leave_the_account_ten(self, devices):
        anna, _ = devices.person()
        oldest = devices.stored(anna, subscription())
        for _ in range(9):
            devices.stored(anna, subscription())
        stores = [WorkInAThread(partial(devices.stored, anna, subscription())) for _ in range(2)]

        # Both stores are under way before either can finish: the first has to remove the row held here.
        with devices.engine.begin() as connection:
            held = select(web_push_subscriptions).where(web_push_subscriptions.c.id == oldest)
            connection.execute(held.with_for_update())
            for waiting, store in enumerate(stores, start=1):
                store.start()
                wait_until_a_session_waits_for_a_lock(devices.engine, store, sessions=waiting)
        for store in stores:
            store.join()

        assert len(devices.rows()) == 10

    @pytest.mark.parametrize("subscription_id", ["0" * 32, "unknown"])
    def test_an_unknown_id_is_not_found(self, devices, subscription_id):
        anna, _ = devices.person()
        devices.stored(anna, subscription())

        assert devices.removed(anna, subscription_id) == 404
        assert len(devices.rows()) == 1


class TestKey:
    def test_the_key_is_the_public_half_of_the_configured_key_and_verifies_a_pushs_token(self, devices):
        anna, _ = devices.person()
        devices.stored(anna, subscription())

        answer = devices.public_key(anna)

        configured = load_pem_private_key(devices.key_file.read_bytes(), password=None).public_key()
        assert (answer.status_code, answer.json()) == (200, {"key": base64url(point(configured))})
        # The service takes a push only when its token verifies against the configured key, which it names as `k`.
        (push,) = devices.service.pushes
        assert push.faults == ()
        assert push.headers["authorization"].endswith(f"k={answer.json()['key']}")

    def test_the_key_answer_forbids_a_cache(self, devices):
        anna, _ = devices.person()

        assert devices.public_key(anna).headers.get("cache-control") == "no-store"


class TestNoStore:
    def test_every_answer_of_both_routes_forbids_a_cache(self, devices):
        anna, _ = devices.person()
        stored = devices.store(anna, subscription())
        answers = [
            stored,
            devices.store(anna, subscription("https://push.example.com/send/dev1ce")),
            devices.remove(anna, stored.json()["id"]),
            devices.remove(anna, stored.json()["id"]),
        ]

        assert [answer.headers.get("cache-control") for answer in answers] == ["no-store"] * len(answers)


def endpoint(sent, case):
    return pytest.param({"endpoint": sent}, id=case)


class TestRefusing:
    @pytest.mark.parametrize(
        "change",
        [
            endpoint("http://fcm.googleapis.com/fcm/send/dev1ce", "plain http"),
            endpoint("https://someone:pa55@fcm.googleapis.com/fcm/send/dev1ce", "user info"),
            endpoint("https://fcm.googleapis.com:8443/fcm/send/dev1ce", "another port"),
            endpoint("https://fcm.googleapis.com:443/fcm/send/dev1ce", "the port https has anyway"),
            endpoint("https://fcm.googleapis.com/fcm/send/dev1ce#part", "a fragment"),
            endpoint(f"{CHROME_ENDPOINT}-".ljust(MAXIMUM_ENDPOINT_LENGTH + 1, "a"), "over the length"),
            endpoint("https://push.example.com/send/dev1ce", "a host outside the list"),
            endpoint("https://evilpush.apple.com/dev1ce", "a listed name preceded without a dot"),
            endpoint("https://fcm.googleapis.com.example.com/dev1ce", "a listed name followed by another domain"),
            endpoint("https://192.0.2.7/fcm/send/dev1ce", "an IP address"),
            endpoint("https://fcm.googleapis.com./fcm/send/dev1ce", "a trailing dot"),
            endpoint("https://fcm.googleapis.com\\fcm\\send\\dev1ce", "a backslash"),
            endpoint("https://fcm.googleapis.com/fcm/send/dev1\tce", "a control character"),
            endpoint("https://fcm.googleapis.com/fcm/send/dev1 ce", "whitespace inside"),
            endpoint(" https://fcm.googleapis.com/fcm/send/dev1ce", "whitespace before"),
            endpoint("https://fcm.g\u043eogleapis.com/fcm/send/dev1ce", "a non-ASCII host"),
            endpoint("https://FCM.googleapis.com/fcm/send/dev1ce", "a host in mixed case"),
            endpoint("fcm.googleapis.com/fcm/send/dev1ce", "no URL"),
            endpoint("data:dev1ce-without-a-host", "no host"),
            pytest.param({"p256dh": base64url(b"\x04" + bytes(range(63)))}, id="a key of the wrong length"),
            pytest.param({"p256dh": base64url(b"\x02" + bytes(range(32)))}, id="a compressed key"),
            pytest.param({"p256dh": base64url(b"\x04" + bytes([1]) * 64)}, id="a point off the curve"),
            pytest.param({"p256dh": "\u00e9" * 87}, id="a key that is no ASCII text"),
            pytest.param({"auth": base64url(bytes(range(15)))}, id="a secret of 15 bytes"),
            pytest.param({"auth": base64url(bytes(range(17)))}, id="a secret of 17 bytes"),
            pytest.param({"auth": base64url(bytes(range(16))) + "=="}, id="a padded secret"),
            pytest.param({"auth": "A" * 21 + "B"}, id="a secret with stray bits"),
        ],
    )
    def test_refuses_the_subscription_and_repeats_none_of_it(self, devices, change):
        anna, _ = devices.person()
        body = subscription(**change)

        answer = devices.store(anna, body)

        assert answer.status_code == 422
        assert [value for value in (body["endpoint"], *body["keys"].values()) if value in answer.text] == []
        assert devices.rows() == []
        assert answer.json()["reason"] in {line.get("reason") for line in devices.logs.all()}

    def test_refuses_an_unknown_member_without_repeating_it(self, devices):
        anna, _ = devices.person()
        body = {**subscription(), "note": "dev1ce-n0te"}

        answer = devices.store(anna, body)

        assert answer.status_code == 422
        sent = (body["endpoint"], *body["keys"].values(), body["note"])
        assert [value for value in sent if value in answer.text] == []


CHROME = f"{CHROME_ENDPOINT}-ch1"
FIREFOX = "https://updates.push.services.mozilla.com/wpush/v2/f1re"
SAFARI = "https://web.push.apple.com/QGsaf4ri"
WINDOWS = "https://wns2-par02p.notify.windows.com/w/?token=BQYAAAB%2bw1n"


class TestConfirming:
    @pytest.mark.parametrize(
        "address",
        [
            pytest.param(CHROME, id="Chrome"),
            pytest.param(FIREFOX, id="Firefox"),
            pytest.param(SAFARI, id="Safari"),
            pytest.param(WINDOWS, id="Windows"),
        ],
    )
    @pytest.mark.parametrize("language", ["de", "en"])
    def test_a_new_subscription_gets_one_push_that_only_its_device_reads(self, devices, address, language):
        anna, _ = devices.person(language=language)
        device = Device()

        subscription_id = devices.stored(anna, subscription(address, device=device))

        (push,) = devices.service.pushes
        assert (push.url, push.faults) == (address, ())
        assert device.reads(push) == {
            "web_push": 8030,
            "notification": {
                "title": words(language, "app.name"),
                "body": words(language, "push.confirmation"),
                "navigate": TEST_PUBLIC_ORIGIN,
            },
        }
        assert devices.push_lines() == [(subscription_id, "ok", None)]

    def test_the_push_is_sent_after_the_answer(self, devices):
        anna, _ = devices.person()

        devices.stored(anna, subscription())

        (request,) = devices.logs.request_lines()
        (push,) = devices.logs.events("web_push.ended")
        lines = devices.logs.all()
        assert lines.index(request) < lines.index(push)

    @pytest.mark.parametrize(
        "again",
        [
            pytest.param(lambda devices, anna, body: (anna, body), id="by the same account"),
            pytest.param(lambda devices, anna, body: (anna, subscription(body["endpoint"])), id="with keys of its own"),
            pytest.param(lambda devices, anna, body: (devices.person()[0], body), id="by another account"),
        ],
    )
    def test_an_endpoint_stored_again_gets_no_further_push(self, devices, again):
        anna, _ = devices.person()
        body = subscription()
        devices.stored(anna, body)

        devices.stored(*again(devices, anna, body))

        assert len(devices.service.pushes) == 1

    def test_an_endpoint_stored_after_its_removal_gets_a_push_again(self, devices):
        anna, _ = devices.person()
        body = subscription()
        devices.removed(anna, devices.stored(anna, body))

        devices.stored(anna, body)

        assert len(devices.service.pushes) == 2

    def test_two_stores_of_one_new_endpoint_at_once_send_one_push(self, devices):
        body = subscription()
        stores = [WorkInAThread(partial(devices.stored, devices.person()[0], body)) for _ in range(2)]
        # Neither store can write before both are under way.
        with devices.engine.begin() as connection:
            connection.execute(text("LOCK TABLE web_push_subscriptions IN EXCLUSIVE MODE"))
            for waiting, store in enumerate(stores, start=1):
                store.start()
                wait_until_a_session_waits_for_a_lock(devices.engine, store, sessions=waiting)
        for store in stores:
            store.join()

        assert len(devices.service.pushes) == 1

    def test_two_pushes_to_one_device_share_no_salt_one_time_key_cookie_or_trace(self, devices):
        anna, _ = devices.person()
        body = subscription()
        devices.service.answer = answering(201, **{"set-cookie": "device=abc; Path=/"})

        devices.removed(anna, devices.stored(anna, body))
        devices.stored(anna, body)

        first, second = devices.service.pushes
        assert first.salt != second.salt
        assert first.one_time_key != second.one_time_key
        assert "cookie" not in second.headers
        request_traces = {line["trace_id"] for line in devices.logs.request_lines()}
        assert len({first.trace_id, second.trace_id} - request_traces) == 2

    def test_one_token_serves_a_service_until_less_than_six_hours_remain_and_then_a_new_one(self, devices_with):
        start = 1_800_000_000
        now = [start]
        devices = devices_with(clock=lambda: now[0])
        anna, _ = devices.person()

        for elapsed in (0, 6 * 3600, 6 * 3600 + 1):
            now[0] = start + elapsed
            devices.stored(anna, subscription())

        first, second, third = devices.service.pushes
        assert [push.faults for push in devices.service.pushes] == [(), (), ()]
        assert first.token == second.token
        assert second.token != third.token

    @pytest.mark.parametrize(
        ("answer", "options", "outcome", "kept"),
        [
            pytest.param(answering(404), {}, PushOutcome.GONE, False, id="404 deletes the row"),
            pytest.param(answering(410), {}, PushOutcome.GONE, False, id="410 deletes the row"),
            pytest.param(answering(500), {}, PushOutcome.REFUSED, True, id="500"),
            pytest.param(answering(403), {}, PushOutcome.REFUSED, True, id="403"),
            pytest.param(answering(429), {}, PushOutcome.REFUSED, True, id="429"),
            pytest.param(
                answering(307, location="https://fcm.googleapis.com/fcm/send/elsewhere"),
                {},
                PushOutcome.REFUSED,
                True,
                id="a redirect, which is not followed",
            ),
            pytest.param(refused_connection, {}, PushOutcome.UNREACHABLE, True, id="a refused connection"),
            pytest.param(
                silence, {"time_limit_seconds": 0.05}, PushOutcome.TIMED_OUT, True, id="a service that never answers"
            ),
        ],
    )
    def test_the_row_goes_only_for_an_address_the_service_no_longer_knows(
        self, devices_with, answer, options, outcome, kept
    ):
        devices = devices_with(**options)
        devices.service.answer = answer
        anna, _ = devices.person()

        subscription_id = devices.stored(anna, subscription())

        assert len(devices.service.pushes) == 1
        assert [row.id for row in devices.rows()] == ([subscription_id] if kept else [])
        ended = "ok" if outcome is PushOutcome.GONE else "failed"
        assert devices.push_lines() == [(subscription_id, ended, outcome)]

    def test_a_failure_nobody_foresaw_keeps_the_row_and_logs_its_kind_without_its_text(self, devices):
        devices.service.answer = unforeseen_failure
        devices.sent.append("https://fcm.googleapis.com/fcm/send/in-a-failure-text")
        anna, _ = devices.person()

        subscription_id = devices.stored(anna, subscription())

        assert [row.id for row in devices.rows()] == [subscription_id]
        (line,) = devices.logs.events("web_push.ended")
        assert (line["outcome"], line["error_type"]) == ("failed", "RuntimeError")
