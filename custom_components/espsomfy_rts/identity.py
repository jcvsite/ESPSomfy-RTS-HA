"""Hub identity proof (protocol v1, see docs/plans/device-identity.md).

Firmware that supports it publishes an ECDSA P-256 public key (``idKey`` in
``/discovery``) and signs a challenge on ``/identity``. HA pins the key the first
time it sees it and, before following the hub to a new IP from discovery, checks
that the new address can sign with the pinned key.

No Home Assistant imports here, so this module can be tested on its own.
"""

from __future__ import annotations

import base64
import binascii
import secrets

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_der_public_key

IDENTITY_PREFIX = "espsomfy-id-v1"


def new_nonce() -> str:
    """Return a random 128-bit challenge as 32 hex characters."""
    return secrets.token_hex(16)


def identity_message(server_id: str, nonce: str) -> bytes:
    """Bytes the hub signs: ``espsomfy-id-v1:<serverId>:<nonce>``."""
    return f"{IDENTITY_PREFIX}:{server_id}:{nonce}".encode("ascii")


def verify_identity_proof(
    public_key_b64: str, server_id: str, nonce: str, signature_b64: str
) -> bool:
    """Return True when the signature proves the pinned key signed this challenge.

    Any malformed key or signature, or a key that isn't P-256, returns False.
    """
    try:
        key = load_der_public_key(base64.b64decode(public_key_b64, validate=True))
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(
            key.curve, ec.SECP256R1
        ):
            return False
        key.verify(
            base64.b64decode(signature_b64, validate=True),
            identity_message(server_id, nonce),
            ec.ECDSA(hashes.SHA256()),
        )
    except (
        InvalidSignature,
        UnsupportedAlgorithm,
        ValueError,
        TypeError,
        binascii.Error,
        UnicodeError,
    ):
        return False
    return True
