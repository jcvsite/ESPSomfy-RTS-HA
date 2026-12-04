"""Tests for the hub identity proof (docs/plans/device-identity.md).

Loads identity.py by path: the package __init__ needs Home Assistant, this module
doesn't. Run: python -m pytest tests
"""

from __future__ import annotations

import base64
import importlib.util
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

_PATH = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "espsomfy_rts"
    / "identity.py"
)
_spec = importlib.util.spec_from_file_location("espsomfy_identity", _PATH)
identity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(identity)

SERVER_ID = "A1B2C3"


def _pub_b64(key: ec.EllipticCurvePrivateKey) -> str:
    der = key.public_key().public_bytes(
        Encoding.DER, PublicFormat.SubjectPublicKeyInfo
    )
    return base64.b64encode(der).decode()


def _sign(key: ec.EllipticCurvePrivateKey, server_id: str, nonce: str) -> str:
    """What the firmware does on GET /identity."""
    sig = key.sign(
        f"espsomfy-id-v1:{server_id}:{nonce}".encode(), ec.ECDSA(hashes.SHA256())
    )
    return base64.b64encode(sig).decode()


@pytest.fixture
def device_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


def test_nonce_is_32_hex_chars_and_random():
    a, b = identity.new_nonce(), identity.new_nonce()
    assert len(a) == 32 and int(a, 16) >= 0
    assert a != b


def test_real_hub_verifies(device_key):
    nonce = identity.new_nonce()
    sig = _sign(device_key, SERVER_ID, nonce)
    assert identity.verify_identity_proof(_pub_b64(device_key), SERVER_ID, nonce, sig)


def test_other_key_is_rejected(device_key):
    """A spoofer with its own key can't pass for the pinned hub."""
    spoofer = ec.generate_private_key(ec.SECP256R1())
    nonce = identity.new_nonce()
    sig = _sign(spoofer, SERVER_ID, nonce)
    assert not identity.verify_identity_proof(
        _pub_b64(device_key), SERVER_ID, nonce, sig
    )


def test_replayed_signature_for_old_nonce_is_rejected(device_key):
    sig = _sign(device_key, SERVER_ID, identity.new_nonce())
    assert not identity.verify_identity_proof(
        _pub_b64(device_key), SERVER_ID, identity.new_nonce(), sig
    )


def test_signature_for_other_server_id_is_rejected(device_key):
    nonce = identity.new_nonce()
    sig = _sign(device_key, "FFFFFF", nonce)
    assert not identity.verify_identity_proof(
        _pub_b64(device_key), SERVER_ID, nonce, sig
    )


@pytest.mark.parametrize(
    ("key", "sig"),
    [
        ("not base64!", "AAAA"),
        ("AAAA", "AAAA"),
        ("", ""),
        (None, None),
    ],
)
def test_garbage_returns_false(key, sig):
    assert not identity.verify_identity_proof(key, SERVER_ID, "00" * 16, sig)


def test_non_p256_key_is_rejected():
    key = ec.generate_private_key(ec.SECP384R1())
    nonce = identity.new_nonce()
    sig = base64.b64encode(
        key.sign(
            identity.identity_message(SERVER_ID, nonce), ec.ECDSA(hashes.SHA256())
        )
    ).decode()
    assert not identity.verify_identity_proof(_pub_b64(key), SERVER_ID, nonce, sig)
