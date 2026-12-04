# Manual regression checks

The repo has no automated test suite (CI runs hassfest + HACS validation only).
Run these on a real Home Assistant instance before a release.

## R1 — HA device-registry deprecations (2026-12-04)

Fixed: `via_device` → `via_device_id` and `async_get_device` → `async_get_device_by_identifier`.

1. On **HA 2026.12+**: restart HA with an ESPSomfy hub configured.
   - The log has **no** `espsomfy_rts` warnings about `via_device` or `async_get_device`.
   - Settings → Devices → each shade / group / room / RF switch shows **"Connected via"** the hub.
2. Change the firmware version (update or downgrade): the hub device's firmware version updates.
3. On an **older HA** (e.g. 2024.6–2026.11): the integration loads, and child devices still show "Connected via" the hub.

## R2 — Review fixes H1–H6 (2026-12-04)

1. **Reconnect backoff:** power off the hub (or block port 8080). The log shows reconnect attempts slowing to one per minute, not a flood; HA CPU stays normal. Power it back on: covers update again within about a minute.
2. **Unload during outage:** with the hub off, disable the integration. No new connection attempts appear afterwards.
3. **Config flow errors:** add the integration with an IP that has nothing on it → "Failed to connect". Use the IP of another web device (e.g. the router) → "Device not found".
4. **Reauth:** set a PIN or password on the hub, then change it on the device only. Restart HA → a "Reconfigure" notice appears; entering the new PIN/password fixes it and the entry reloads. A wrong value shows an error in the form.
5. **Discovery host change:** change the hub's IP (with and without a PIN/password set) → HA follows the new IP automatically, as before.
6. **Backup:** press Backup → a file appears in `/config/ESPSomfyRTS_<serverId>/`.
7. **Firmware install** from the HA update entity still works (version passed as `?ver=`).

## R3 — Verified hub identity (after firmware with protocol v1 ships)

Automated: `python -m pytest tests` (signature checks). With the firmware:

1. Update the hub firmware, restart HA → the ESPSomfy entry in `/config/.storage/core.config_entries` has `identity_key` in its `data`.
2. Change the hub's IP → HA follows it (the signed challenge passes).
3. From another LAN host, announce `_espsomfy_rts._tcp` with the hub's `serverId` → HA logs "could not prove it is the paired hub" and keeps the old host.
4. Erase and reflash the ESP32 (new key) → HA logs "different identity key" and keeps working on the same IP; entering the host under Configure accepts the new key.
5. On current firmware (no `idKey`): nothing is stored and IP changes are followed as before.
