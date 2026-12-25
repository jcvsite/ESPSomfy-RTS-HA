# Changelog — ESPSomfy-RTS-HA (community fork)

Fork of [rstrouse/ESPSomfy-RTS-HA](https://github.com/rstrouse/ESPSomfy-RTS-HA) for use with [jcvsite/ESPSomfy-RTS](https://github.com/jcvsite/ESPSomfy-RTS) firmware **v3.4.5+**.

---

## 2.6.3 — 2026-12-25

Works with the same firmware as 2.6.1/2.6.2 (**[jcvsite/ESPSomfy-RTS](https://github.com/jcvsite/ESPSomfy-RTS) v3.4.5+**); no firmware update needed.

### Added
- **Multi-NIC support with Automatic or Manual NIC selector (2026-12-25).** Both the Add Integration and Configure dialogs now include a **Network interface (NIC)** dropdown listing **Automatic (try all adapters)** plus each Home Assistant adapter with its IP (e.g. `enp6s18 (192.168.1.85)`), or a manually entered interface name. In **Automatic** mode, when the OS default route cannot reach the hub, the integration probes all adapters in parallel via Linux `SO_BINDTODEVICE`, binds HTTP (`:8081`) and WebSocket (`:8080`) to the working adapter, and caches it for fast restarts. Picking a specific NIC pins both HTTP and WebSocket strictly to that adapter. Single-NIC setups default to Automatic and keep using HA's shared session with no overhead. (Translations: en/ar/de/es/fr.)

### Fixed
- **HA logs in again when the hub rejects its API key.** If a command, settings change, backup or shade/group list request gets "401 unauthorized", HA fetches a new key with the stored username/password/PIN and retries once, at most one login per 30 s. If the hub rejects the stored login, HA shows the re-login prompt. Before, every command failed until the integration was reloaded. Needed before firmware changes how API keys are made (firmware TODO F5).
- **Hub without stored login asks you to log in.** If the hub turns on a PIN or password after HA was set up without one, HA now shows the re-login prompt instead of failing every command. (2026-12-04)
- **Requests can't hang forever.** Every HTTP call to the hub now times out after 30 s; a hub that stops answering shows as unavailable instead of blocking updates. (2026-12-04)
- **Backup or firmware install failures are reported.** The Update entity now shows an error in HA when the backup before an update or the install itself fails, instead of finishing silently. The progress bar no longer divides by zero when the hub reports no size. (2026-12-04)
- **Reboot button** shows for firmware 2.3.0 and newer (the version check compared text instead of version numbers). (2026-12-04)
- **SSDP discovery works.** The manifest declared SSDP but the setup flow had no handler for it, so SSDP finds were dropped; they now follow the same path as zeroconf (including following a hub to a new IP). (2026-12-04)
- **Clean unload.** Reloading or removing the integration unloads the entities first, then closes the WebSocket. (2026-12-04)

### Changed
- **New logo (2026-12-04):** a window with a half-lowered blind and a radio signal on the same blue tile, shown in HA's integration list, device pages and the README. Redrawn from a Grok image concept; `brand/_gen.py` regenerates all PNGs and `icon.svg`.
- Uses `entry.runtime_data` and passes the config entry to the data coordinator (HA 2024.11+), as current HA expects; older HA versions keep the previous behaviour. Discovery and config-flow imports use the new HA module paths with fallbacks back to HA 2024.6. (2026-12-04)

## 2.6.2 — 2026-12-04

Works with the same firmware as 2.6.1 (**[jcvsite/ESPSomfy-RTS](https://github.com/jcvsite/ESPSomfy-RTS) v3.4.5+**); no firmware update needed. Recommended for Home Assistant 2026.12+.

### Fixed
- Home Assistant 2026.12+ no longer logs deprecation warnings for ESPSomfy RTS at startup (these calls would stop working in HA **2027.8.0**):
  - Shade, group, room and fixed-code switch devices now link to the hub with `via_device_id` (the hub's registry id) instead of the deprecated `via_device`. The hub device is registered first, so the link holds whichever platform loads first.
  - The firmware-version update of the hub device uses `async_get_device_by_identifier` instead of the deprecated `async_get_device`.
  - Older HA versions (down to 2024.6) keep using `via_device` / `async_get_device`, so nothing changes for them.
- **WebSocket reconnect storm:** when the hub refuses the socket, HA now waits 1, 2, 4 … up to 60 s between attempts instead of retrying in a tight loop (which kept an HA worker thread busy and flooded entity updates). A reconnect queued just before unload no longer reopens the socket.
- **Setup errors:** an unreachable host now shows "Failed to connect", and a host that isn't an ESPSomfy device shows "Device not found", instead of "Unexpected error".

### Security
- **Discovery without a serverId is ignored.** Before, such devices all got the same id and could rewrite each other's host. HA still follows a hub to a new IP automatically, as before.
- **Ready for verified hub identity (dormant).** Future firmware can publish a public key and sign a challenge. HA then stores the key the first time it sees it and follows a new IP from discovery only when the new address proves it holds that key, so a device announcing your hub's id can't redirect it. Current firmware doesn't send a key, so nothing changes yet. Protocol: `docs/plans/device-identity.md`.
- **Backups stay inside the HA config folder.** The backup folder name is built from the device's serverId, which is now limited to letters, digits, `_` and `-`.
- **Firmware version is URL-encoded** when asking the hub to install an update, so it can't add extra request parameters.
- **Wrong login now asks you to log in again.** When the hub rejects the stored username, password or PIN, HA shows a re-authentication prompt (new `reauth_confirm` step, en/de/es/fr) instead of silently failing every command.

## 2.6.1 — 2026-08-16

Initial public release of this Home Assistant integration fork (**v2.6.1**). Pair with firmware **[jcvsite/ESPSomfy-RTS](https://github.com/jcvsite/ESPSomfy-RTS) v3.4.5+** (room covers / scenes need **v3.4.0+**).

### Covers and control
- Position scale **100% open / 0% closed** (matches device UI and HA covers)
- Cover Stop uses API **`stop`** (actually stops; not favorite My while moving)
- Invert open/close, invert position %, travel times, and calibrate — config entities **synced to the ESP**
- Cover pictures by type (curtain, blind, shutter, awning, garage, gate) with open / partial / closed graphics
- Entity names use the device name only; room is a suggested HA area (not a name prefix)
- **Always enable controls** option (default) so Open/Close/Stop stay usable while moving; optional follow-status greying
- Multi-cover Close is serialized to the ESP so parallel requests do not race the RF TX

### Rooms, scenes, and FixedCode
- **One cover per room** (Open / Stop / Close; firmware RF queue)
- Services **`apply_scene`** and **`room_command`** (`host=` when more than one hub is configured)
- Fixed-code RF switches (learn / TX 433 MHz ON/OFF), invert ON/OFF, single-button remotes, anti-spam matching firmware

### Reliability and packaging
- Manifest, issues, docs, and firmware-update links point at this fork (`jcvsite`)
- Brand icon/logo for HACS / HA
- API calls send the login apikey; reload logs in when credentials are stored
- Firmware Install uses the selected version; release notes link to `jcvsite/ESPSomfy-RTS`
- WebSocket: mark connected only after the socket opens; bad frames no longer kill the listener
- Room covers honor awning semantics and Invert %; calibrate number uses the same HA↔ESP mapping as the cover service
- Translations: en / de / es / fr
- Docs: Alexa via HA Cloud; firmware Hue bridge under Network → Alexa (no-HA alternative)
- Cover registry `device_class` aligns with shade types (shutter / garage / gate)
