"""Which browser subscription Skat accepts: an address at one of the browser makers' push services, and the two keys a
message to it is encrypted for.

A client chooses the address Skat posts to, so the accepted address is the one rebuilt from its parsed parts and never
the text as sent: a text that another parser could read as another host differs from its rebuilt form.
"""

import base64
import string
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import AnyUrl, ValidationError

# The push services of the browsers' makers; an address at one of them or at a subdomain of one is accepted.
PUSH_SERVICE_HOSTS: Final = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)
MAXIMUM_ENDPOINT_LENGTH: Final = 2048

# RFC 8291, sections 3.1 and 3.2: an uncompressed point on P-256 and an authentication secret.
P256DH_BYTES: Final = 65
AUTH_BYTES: Final = 16

_BASE64URL_ALPHABET: Final = frozenset(string.ascii_letters + string.digits + "-_")


class SubscriptionRefusal(StrEnum):
    ENDPOINT_TOO_LONG = "endpoint_too_long"
    ENDPOINT_NOT_A_URL = "endpoint_not_a_url"
    ENDPOINT_NOT_HTTPS = "endpoint_not_https"
    ENDPOINT_NOT_REBUILT = "endpoint_not_rebuilt"
    ENDPOINT_HOST_UNLISTED = "endpoint_host_unlisted"
    P256DH_INVALID = "p256dh_invalid"
    AUTH_INVALID = "auth_invalid"


@dataclass(frozen=True, repr=False)
class CheckedSubscription:
    """A subscription Skat takes, as `checked_subscription` makes it: the address is the rebuilt one and the origin is
    its own. The repr names neither address nor keys, which together ring the device.
    """

    endpoint: str
    origin: str
    device_key: ec.EllipticCurvePublicKey
    auth: bytes


def base64url(raw: bytes) -> str:
    """The unpadded base64url spelling of `raw`, the form web push writes its bytes in."""
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _rebuilt_endpoint(sent: str) -> tuple[str, str] | SubscriptionRefusal:
    """The origin and the address rebuilt from the parsed parts of `sent`, where Skat takes it."""
    if len(sent) > MAXIMUM_ENDPOINT_LENGTH:
        return SubscriptionRefusal.ENDPOINT_TOO_LONG
    try:
        url = AnyUrl(sent)
    except ValidationError:
        return SubscriptionRefusal.ENDPOINT_NOT_A_URL
    if url.scheme != "https":
        return SubscriptionRefusal.ENDPOINT_NOT_HTTPS
    # An address without a host fails the comparison below.
    host = str(url.host)
    query = "" if url.query is None else f"?{url.query}"
    # User info, a port and a fragment are no part of the rebuilt address, so a text that has one differs from it.
    rebuilt = f"https://{host}{url.path}{query}"
    if rebuilt != sent:
        return SubscriptionRefusal.ENDPOINT_NOT_REBUILT
    if not any(host == service or host.endswith(f".{service}") for service in PUSH_SERVICE_HOSTS):
        return SubscriptionRefusal.ENDPOINT_HOST_UNLISTED
    return f"https://{host}", rebuilt


def _decoded(sent: str, length: int) -> bytes | None:
    """The `length` bytes that `sent` is the one unpadded base64url spelling of, else None."""
    if len(sent) != (length * 4 + 2) // 3 or not _BASE64URL_ALPHABET.issuperset(sent):
        return None
    raw = base64.urlsafe_b64decode(sent + "=" * (-len(sent) % 4))
    return raw if base64url(raw) == sent else None


def _browser_key(sent: str) -> ec.EllipticCurvePublicKey | None:
    point = _decoded(sent, P256DH_BYTES)
    if point is None:
        return None
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    except ValueError:
        return None


def checked_subscription(endpoint: str, p256dh: str, auth: str) -> CheckedSubscription | SubscriptionRefusal:
    """The subscription to store and ring, where Skat takes the address and both keys; else why it does not."""
    rebuilt = _rebuilt_endpoint(endpoint)
    if isinstance(rebuilt, SubscriptionRefusal):
        return rebuilt
    device_key = _browser_key(p256dh)
    if device_key is None:
        return SubscriptionRefusal.P256DH_INVALID
    secret = _decoded(auth, AUTH_BYTES)
    if secret is None:
        return SubscriptionRefusal.AUTH_INVALID
    origin, address = rebuilt
    return CheckedSubscription(endpoint=address, origin=origin, device_key=device_key, auth=secret)
