"""The push Skat sends: encrypted as RFC 8291 says, and signed with a token it keeps for each service."""

import asyncio
import base64

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from skat.host.main import web_push_sender
from skat.web.web_push import SubscriptionRequest
from skat.web_push.sender import MAXIMUM_HELD_TOKENS, encrypted_record
from skat.web_push.target import CheckedSubscription, checked_subscription
from tests.support.push_service import Device, PushService
from tests.support.sign_in_settings import TEST_PUBLIC_ORIGIN

pytestmark = pytest.mark.integration


def decoded(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def test_encrypts_the_example_of_rfc_8291_byte_for_byte():
    """The values are the published example of RFC 8291, appendix A; nothing here is a key of anyone's."""
    device_point = "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
    senders_scalar = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
    device_secret = "BTBZMqHH6r4Tts7J_aSIgg"
    message = "V2hlbiBJIGdyb3cgdXAsIEkgd2FudCB0byBiZSBhIHdhdGVybWVsb24"
    published = (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3j"
        "l7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )

    body = encrypted_record(
        decoded(message),
        device_key=ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), decoded(device_point)),
        auth=decoded(device_secret),
        one_time_key=ec.derive_private_key(int.from_bytes(decoded(senders_scalar)), ec.SECP256R1()),
        salt=decoded("DGv6ra1nlYgDCS1FRnbzlw"),
    )

    assert body == decoded(published)


@pytest.fixture
def sender_and_service(sign_in_settings):
    """Skat's sender and the push service double its pushes reach."""
    settings = sign_in_settings().settings
    service = PushService(settings.web_push_key_file, contact=TEST_PUBLIC_ORIGIN)
    return web_push_sender(settings, transport=service.transport), service


def send_to(sender, numbers):
    """One push to each numbered service of Apple's, in this order."""
    keys = Device().keys

    async def send_all():
        for number in numbers:
            subscription = checked_subscription(
                f"https://s{number}.push.apple.com/device", keys["p256dh"], keys["auth"]
            )
            await sender.send(subscription, b"{}", time_to_live_seconds=900, topic="t" * 32)

    asyncio.run(send_all())


def test_holds_tokens_for_a_bounded_number_of_services(sender_and_service):
    """A member chooses the subdomain of the address, so the services a token is signed for have no natural end."""
    sender, service = sender_and_service

    newest = MAXIMUM_HELD_TOKENS
    send_to(sender, [*range(newest + 1), newest, 0])

    tokens = [push.token for push in service.pushes]
    assert tokens[-2] == tokens[newest]
    assert tokens[-1] != tokens[0]


def test_a_dump_of_the_sender_shows_no_token_it_holds(sender_and_service):
    """A token signs pushes as Skat for hours, so no traceback or debugger output may print one."""
    sender, service = sender_and_service

    send_to(sender, [0])

    assert service.pushes[0].token not in repr(vars(sender))


def test_a_dump_of_a_subscription_shows_neither_its_address_nor_its_keys():
    """The address and the keys together ring the device, so no traceback or debugger output may print one."""
    endpoint, keys = "https://web.push.apple.com/device", Device().keys
    request = SubscriptionRequest.model_validate({"endpoint": endpoint, "keys": keys})
    subscription = checked_subscription(endpoint, keys["p256dh"], keys["auth"])
    assert isinstance(subscription, CheckedSubscription)

    dumped = repr(request) + repr(subscription)

    assert not [secret for secret in (endpoint, keys["p256dh"], keys["auth"]) if secret in dumped]
    # The checked record holds the secret as bytes, which a dump prints in another form than the browser's text.
    assert repr(subscription.auth) not in repr(subscription)
