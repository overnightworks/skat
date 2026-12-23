"""One web push: the message encrypted for the device (RFC 8291), signed with Skat's key (RFC 8292) and posted to the
subscription's address at most once.

A push service learns neither the message nor whom it is for.
"""

import asyncio
import secrets
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Final

import httpx2
import jwt
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_private_key

from skat.web_push.target import base64url

if TYPE_CHECKING:
    from collections.abc import Callable

    from skat.web_push.target import CheckedSubscription

# Apple refuses a token renewed within the hour, and a push service one that lives longer than a day.
TOKEN_LIFE_SECONDS: Final = 12 * 3600
TOKEN_RENEWED_BELOW_SECONDS: Final = 6 * 3600
# A member chooses the subdomain of an address, so the services signed for have no natural end.
MAXIMUM_HELD_TOKENS: Final = 128
# RFC 8291, section 4: the whole message is one record of RFC 8188.
RECORD_SIZE: Final = 4096
SALT_BYTES: Final = 16
# RFC 8030, section 7.3: the address is no longer subscribed.
GONE_STATUSES: Final = frozenset({404, 410})


def _point(public_key: ec.EllipticCurvePublicKey) -> bytes:
    return public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def _derived(length: int, *, salt: bytes, info: bytes, material: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(material)


def encrypted_record(
    payload: bytes,
    *,
    device_key: ec.EllipticCurvePublicKey,
    auth: bytes,
    one_time_key: ec.EllipticCurvePrivateKey,
    salt: bytes,
) -> bytes:
    """The `aes128gcm` body that carries `payload` to the device holding `device_key`. A one-time key and a salt
    encrypt one message only.
    """
    one_time_point = _point(one_time_key.public_key())
    info = b"WebPush: info\x00" + _point(device_key) + one_time_point
    secret = _derived(32, salt=auth, info=info, material=one_time_key.exchange(ec.ECDH(), device_key))
    content_key = _derived(16, salt=salt, info=b"Content-Encoding: aes128gcm\x00", material=secret)
    nonce = _derived(12, salt=salt, info=b"Content-Encoding: nonce\x00", material=secret)
    # The delimiter 2 marks the last record, here the only one.
    record = AESGCM(content_key).encrypt(nonce, payload + b"\x02", None)
    return salt + RECORD_SIZE.to_bytes(4) + len(one_time_point).to_bytes(1) + one_time_point + record


class VapidKey:
    """Skat's own key, which signs the token a push service checks against the public half."""

    def __init__(self, private_key: ec.EllipticCurvePrivateKey) -> None:
        self._private_key = private_key
        self.public_key: Final = base64url(_point(private_key.public_key()))

    @classmethod
    def from_pem(cls, pem: str) -> VapidKey | None:
        """The key of a P-256 private key written as PKCS#8 PEM, else None."""
        # The older EC form loads as well, so only the label tells the two apart.
        if not pem.startswith("-----BEGIN PRIVATE KEY-----"):
            return None
        try:
            private_key = load_pem_private_key(pem.encode(), password=None)
        except ValueError, UnsupportedAlgorithm:
            return None
        if isinstance(private_key, ec.EllipticCurvePrivateKey) and isinstance(private_key.curve, ec.SECP256R1):
            return cls(private_key)
        return None

    def token(self, *, audience: str, contact: str, expires_at: int) -> str:
        claims = {"aud": audience, "exp": expires_at, "sub": contact}
        return jwt.encode(claims, self._private_key, algorithm="ES256")


class PushOutcome(StrEnum):
    """How one push ended; the value is its reason code."""

    ACCEPTED = "accepted"
    GONE = "gone"
    REFUSED = "refused"
    UNREACHABLE = "unreachable"
    TIMED_OUT = "timed_out"


@dataclass(frozen=True, repr=False)
class _Token:
    value: str
    expires_at: int


class WebPushSender:
    """Posts pushes signed with one key, naming `contact` as who sends them, each within `time_limit_seconds`.

    `transport` carries the requests; unset, they go to the network.
    """

    def __init__(
        self,
        key: VapidKey,
        *,
        contact: str,
        wall_clock: Callable[[], float],
        time_limit_seconds: float,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._key = key
        self._contact = contact
        self._wall_clock = wall_clock
        self._time_limit_seconds = time_limit_seconds
        self._transport = transport
        self._tokens: dict[str, _Token] = {}

    @property
    def public_key(self) -> str:
        """The public half of the signing key, which a browser subscribes with."""
        return self._key.public_key

    def _token(self, audience: str) -> str:
        """The service's token, a new one once the held one has little left; the service signed for longest ago goes
        first when too many are held.
        """
        now = self._wall_clock()
        held = self._tokens.pop(audience, None)
        if held is None or held.expires_at - now < TOKEN_RENEWED_BELOW_SECONDS:
            expires_at = int(now) + TOKEN_LIFE_SECONDS
            held = _Token(self._key.token(audience=audience, contact=self._contact, expires_at=expires_at), expires_at)
        self._tokens[audience] = held
        if len(self._tokens) > MAXIMUM_HELD_TOKENS:
            del self._tokens[next(iter(self._tokens))]
        return held.value

    async def _status(self, endpoint: str, body: bytes, headers: dict[str, str]) -> int:
        """The status the push service answers. The client is for this push alone, so no cookie and no kept connection
        passes to another device's push; it follows no redirect, and the answer's body stays unread.
        """
        async with (
            httpx2.AsyncClient(transport=self._transport) as client,
            client.stream("POST", endpoint, content=body, headers=headers) as response,
        ):
            return response.status_code

    async def send(
        self, subscription: CheckedSubscription, payload: bytes, *, time_to_live_seconds: int, topic: str
    ) -> PushOutcome:
        headers = {
            "Authorization": f"vapid t={self._token(subscription.origin)}, k={self.public_key}",
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(time_to_live_seconds),
            "Urgency": "high",
            "Topic": topic,
        }
        body = encrypted_record(
            payload,
            device_key=subscription.device_key,
            auth=subscription.auth,
            one_time_key=ec.generate_private_key(ec.SECP256R1()),
            salt=secrets.token_bytes(SALT_BYTES),
        )
        try:
            async with asyncio.timeout(self._time_limit_seconds):
                status = await self._status(subscription.endpoint, body, headers)
        except TimeoutError:
            return PushOutcome.TIMED_OUT
        except httpx2.HTTPError:
            return PushOutcome.UNREACHABLE
        if status in GONE_STATUSES:
            return PushOutcome.GONE
        return PushOutcome.ACCEPTED if httpx2.codes.is_success(status) else PushOutcome.REFUSED
