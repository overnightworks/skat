"""A push service of a browser's maker, reached through the sender's transport, and the device it rings.

The service answers 201 only to a push a real one would take, so a push that a maker would refuse fails here too.
"""

import asyncio
import base64
import json
import re
import secrets
import time
from dataclasses import dataclass, field

import http_ece
import httpx2
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_private_key

LONGEST_TOKEN_SECONDS = 12 * 3600
# An `aes128gcm` body begins with the salt, the record size, the key id's length and the key id, a point on P-256.
SALT_END = 16
RECORD_SIZE_END = 20
KEY_ID_LENGTH_BYTE = 20
KEY_ID_START = 21
RECORD_START = 86
# A tag of 16 bytes and the delimiter leave a record that holds no more than this many bytes of text.
RECORD_OVERHEAD = 17


def base64url(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def point(public_key):
    """A P-256 public key in the uncompressed form, as browsers and push services write it."""
    return public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


@dataclass(frozen=True)
class Device:
    """What one browser holds for its subscription: its private key, which only it has, and the secret."""

    private_key: ec.EllipticCurvePrivateKey = field(default_factory=lambda: ec.generate_private_key(ec.SECP256R1()))
    auth: bytes = field(default_factory=lambda: secrets.token_bytes(16))

    @property
    def keys(self):
        """The two keys as the browser's `PushSubscription.toJSON()` writes them."""
        return {"p256dh": base64url(point(self.private_key.public_key())), "auth": base64url(self.auth)}

    def reads(self, push):
        """The message this device decrypts from a push it was rung with."""
        return json.loads(
            http_ece.decrypt(push.body, private_key=self.private_key, auth_secret=self.auth, version="aes128gcm")
        )


@dataclass(frozen=True)
class Push:
    url: str
    headers: httpx2.Headers
    body: bytes
    # Why a real service would have refused it; empty for a push it takes.
    faults: tuple[str, ...]

    @property
    def salt(self):
        return self.body[:SALT_END]

    @property
    def one_time_key(self):
        return self.body[KEY_ID_START:RECORD_START]

    @property
    def token(self):
        return self.headers["authorization"].removeprefix("vapid t=").partition(",")[0]

    @property
    def trace_id(self):
        return self.headers["traceparent"].split("-")[1]


class PushService:
    """Takes each push sent to it, and answers a sound one as `answer` says, 201 unless a test sets another."""

    def __init__(self, key_file, *, contact, clock=time.time):
        self._public_key = load_pem_private_key(key_file.read_bytes(), password=None).public_key()
        self._contact = contact
        self._clock = clock
        self.pushes: list[Push] = []
        self.answer = answering(201)
        self.transport = httpx2.MockTransport(self._take)

    async def _take(self, request):
        faults = tuple(self._faults(request))
        self.pushes.append(Push(str(request.url), request.headers, request.content, faults))
        return httpx2.Response(400) if faults else await self.answer()

    def _faults(self, request):
        if request.method != "POST":
            yield "method"
        authorization = re.fullmatch(r"vapid t=([^,]+), k=(\S+)", request.headers.get("authorization", ""))
        if authorization is None:
            yield "authorization"
            return
        token, key = authorization.groups()
        if key != base64url(point(self._public_key)):
            yield "k is not the public key"
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=["ES256"],
                audience=f"https://{request.url.host}",
                options={"verify_exp": False, "require": ["aud", "exp", "sub"]},
            )
        except jwt.InvalidTokenError as error:
            yield f"token: {type(error).__name__}"
            return
        if claims["sub"] != self._contact:
            yield "sub is not the contact"
        if not 0 < claims["exp"] - self._clock() <= LONGEST_TOKEN_SECONDS:
            yield "the token is expired or lives too long"
        for name, value in (("content-encoding", "aes128gcm"), ("ttl", "900"), ("urgency", "high")):
            if request.headers.get(name) != value:
                yield name
        if not re.fullmatch(r"[A-Za-z0-9_-]{32}", request.headers.get("topic", "")):
            yield "topic"
        yield from _body_faults(request.content)


def _body_faults(body):
    if len(body) <= RECORD_START or body[KEY_ID_LENGTH_BYTE] != RECORD_START - KEY_ID_START:
        yield "the key id is no P-256 point"
    elif int.from_bytes(body[SALT_END:RECORD_SIZE_END]) <= len(body) - RECORD_START:
        yield "the record size does not hold the record"


def answering(status, **headers):
    async def answer():
        return httpx2.Response(status, headers=headers)

    return answer


async def silence():
    """A service that takes the request and never answers."""
    await asyncio.Event().wait()


async def refused_connection():
    raise httpx2.ConnectError("connection refused")


async def unforeseen_failure():
    """A failure no sender expects, whose text names what no log line may hold."""
    raise RuntimeError("https://fcm.googleapis.com/fcm/send/in-a-failure-text")
