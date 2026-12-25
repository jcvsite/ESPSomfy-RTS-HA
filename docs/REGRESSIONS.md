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

## R4 — Log in again on 401 (2026-12-04)

Current firmware never answers 401 (it doesn't check the key, firmware TODO F1), so
only step 1 can be checked today. Steps 2–4 need firmware with F1, and a hub with a
PIN or password set.

1. Today: covers, settings, backup work as before; no "logging in again" in the log.
2. With F1 firmware: change the PIN on the device only, then move a cover from HA →
   the command fails once, the log shows "answered 401; logging in again" and "rejected
   the stored login", and the "Reconfigure" prompt appears.
3. With F5 firmware (random token secret): update the hub → the first command after
   the update succeeds; the log shows one "logging in again".
4. Hub without a PIN/password: everything works, no login attempts.

## R5 — Review findings H7/H8 (2026-12-04, before 2.6.3)

The one test before release, on current firmware (v3.4.5):

1. Install `main` (HACS → Redownload, or copy `custom_components/espsomfy_rts`), restart
   HA → no errors or warnings from `espsomfy_rts` in the log; hub, shades, groups,
   rooms appear as before.
2. Move a cover from HA, and with the physical remote → both show the new position in HA.
3. Reload the integration (Settings → Devices → ESPSomfy RTS → ⋮ → Reload) → entities
   come back, no "socket" errors in the log.
4. Firmware update entity shows the installed version; no divide-by-zero in the log.
5. Unplug the hub for 2 minutes → entities go unavailable within ~30 s per request, no
   tight reconnect loop in the log; plug it back → entities return.
6. Optional: Settings → Devices → Add → if the hub is found by SSDP it is shown as
   already configured (no duplicate entry).

## R3 — Verified hub identity (after firmware with protocol v1 ships)

Automated: `python -m pytest tests` (signature checks). With the firmware:

1. Update the hub firmware, restart HA → the ESPSomfy entry in `/config/.storage/core.config_entries` has `identity_key` in its `data`.
2. Change the hub's IP → HA follows it (the signed challenge passes).
3. From another LAN host, announce `_espsomfy_rts._tcp` with the hub's `serverId` → HA logs "could not prove it is the paired hub" and keeps the old host.
4. Erase and reflash the ESP32 (new key) → HA logs "different identity key" and keeps working on the same IP; entering the host under Configure accepts the new key.
5. On current firmware (no `idKey`): nothing is stored and IP changes are followed as before.

## R6 — Multi-NIC Home Assistant automatic interface fallback (2026-12-25)

Automated: `python -m pytest tests/test_network_bind.py` (adapter filtering/ordering, socket factory + FD cleanup, WebSocket `sockopt`, parallel probe cancellation). On a dual-NIC Home Assistant host (e.g. Proxmox VM with `enp6s18` and `enp6s19`):

1. Add the ESPSomfy RTS integration using the hub's IP with **Network interface (NIC)** left on **Automatic** when the OS default route picks the non-working NIC → setup succeeds and the log records `ESPSomfy RTS at <host> is reachable via network interface <iface>`.
2. Open **Configure** → dropdown shows **Automatic** plus each NIC with its IP (e.g. `enp6s18 (192.168.1.85)`, `enp6s19 (192.168.3.74)`). Selecting the non-working NIC manually fails with "Failed to connect"; selecting the working NIC manually succeeds and pins that adapter across restarts.
3. Open/close a cover from HA and with the physical remote → HTTP commands (`:8081`) and WebSocket live state (`:8080`) both work.
4. Restart HA or reload the integration → reconnects immediately with no `Unclosed client session` warnings in the log.
5. On a normal single-NIC HA host → uses HA's shared default session (`interface` is not stored) with no extra delay.
