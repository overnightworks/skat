"""A browser's push subscription, stored for the signed-in account and removed again through the real routes."""

import base64
import secrets
from functools import partial

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from logline.testing import captured
from sqlalchemy import select

from skat.store.migrate import create_store_engine
from skat.store.schema import web_push_subscriptions
from skat.store.web_push_subscriptions import PostgresWebPushSubscriptions
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN
from tests.support.table_rows import WorkInAThread, wait_until_a_session_waits_for_a_lock
from tests.web.support.skat import Skat

pytestmark = pytest.mark.postgres

SUBSCRIPTIONS = "/api/web-push/subscriptions"
CHROME_ENDPOINT = "https://fcm.googleapis.com/fcm/send/dev1ce-t0ken"
MAXIMUM_ENDPOINT_LENGTH = 2048


def base64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def browser_key():
    """A device's `p256dh`: a point on P-256 in the uncompressed form."""
    public_key = ec.generate_private_key(ec.SECP256R1()).public_key()
    return base64url(public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))


def subscription(endpoint=None, p256dh=None, auth=None, expiration_time=None):
    """What a browser's `PushSubscription.toJSON()` gives, for a device of its own unless `endpoint` names one."""
    return {
        "endpoint": f"{CHROME_ENDPOINT}-{secrets.token_urlsafe(12)}" if endpoint is None else endpoint,
        "expirationTime": expiration_time,
        "keys": {
            "p256dh": browser_key() if p256dh is None else p256dh,
            "auth": base64url(secrets.token_bytes(16)) if auth is None else auth,
        },
    }


class Devices:
    """The devices of people at one Skat, and every value they sent, which no log line may hold."""

    def __init__(self, skat, engine, logs):
        self.skat = skat
        self.engine = engine
        self.logs = logs
        self.sent = []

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

    def rows(self):
        with self.engine.connect() as connection:
            return connection.execute(select(web_push_subscriptions)).all()


@pytest.fixture
def engine(database_url):
    engine = create_store_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def devices(sign_in_settings, engine):
    with captured("skat") as logs:
        devices = Devices(Skat(sign_in_settings, web_push=PostgresWebPushSubscriptions(engine)), engine, logs)
        yield devices
    for value in devices.sent:
        logs.assert_no_secret(value)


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
