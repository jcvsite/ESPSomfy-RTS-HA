# Plan: verified hub identity for automatic IP following

Status: **HA side implemented (dormant) 2026-12-04 · firmware side not started**

## Problem

HA moves a hub to a new IP when mDNS discovery announces the hub's `serverId`
from another address. The `serverId` is public (broadcast in mDNS, derived from the
MAC), so any host on the LAN can claim it; HA then talks to, and sends the stored
username / password / PIN to, that host.

## Decision (JC, 2026-12-04)

- **Don't break today's behaviour.** HA keeps following IP changes from discovery
  for every hub, as before. Only announcements without a `serverId` are ignored.
- **Prepare a proof of identity** so that, once the firmware supports it, IP
  following is only done for the real hub. Firmware updates (including auto-update)
  turn the feature on without any HA change.

Why a key pair and not a shared secret: the device keeps a private key and only
publishes the public key. HA never needs a secret from the device, so pinning works
even before the firmware login is fixed (review finding F1), and a leaked HA config
doesn't let anyone impersonate the hub.

## Protocol v1

Firmware (to do, `jcvsite/ESPSomfy-RTS`):

1. On first boot after the update, generate an **ECDSA P-256** key pair with mbedTLS
   and store the private key in NVS (namespace e.g. `ID`). Keep it across firmware
   updates and config restores. Only a full flash erase creates a new one.
   Never include it in backups.
2. `GET /discovery` (port 8081) adds
   `"idKey": "<base64 of the DER SubjectPublicKeyInfo public key>"`.
3. New `GET /identity?nonce=<hex>` (port 8081, no login needed). The nonce is 32
   hex chars; reject anything else with 400. Reply:
   ```json
   {"serverId": "<serverId>", "sig": "<base64 DER ECDSA-SHA256 signature>"}
   ```
   over the bytes `espsomfy-id-v1:<serverId>:<nonce>` (ASCII).

HA (done, `custom_components/espsomfy_rts`):

- `identity.py`: builds the message and verifies the signature (`cryptography`,
  already a Home Assistant core dependency).
- **Pinning (trust on first use):** at setup, if `/discovery` has `idKey` and the
  entry has no `identity_key`, store it in the entry data. A different key later is
  logged and not stored.
- **Discovery at a new IP:** if the entry has a pinned key, HA sends a random nonce
  to `/identity` on the new address and follows only when the signature verifies.
  Without a pinned key (all hubs on current firmware), HA follows as before.
- **Manual host change (Options):** user-initiated, so the key reported by the new
  host replaces the pinned key (e.g. a replaced ESP32 board).

## Limits

- Trust on first use: if a spoofer answers the very first setup, HA pins the
  spoofer's key. Same trust model as SSH host keys.
- Protects host changes only. The HTTP API is still plain text, and the firmware
  login (F1) must be fixed for the credentials to be worth protecting.

## Test

- `tests/test_identity.py` checks signing/verifying (run `python -m pytest tests`).
- After the firmware ships: manual check R3 in `docs/REGRESSIONS.md`.
