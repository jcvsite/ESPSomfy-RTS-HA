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
