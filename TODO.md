# TODO — ESPSomfy-RTS-HA

`[x]` done · `[~]` needs a device / real HA · `[ ]` open

- [x] HA 2026.12 deprecations: `via_device` → `via_device_id`, `async_get_device` → `async_get_device_by_identifier` (2026-12-04; JC confirmed no warnings in the log on HA 2026.12+)
- [x] Same fix: shade / group / room / RF switch devices show "Connected via" the hub on HA 2026.12+ (JC confirmed 2026-12-04)
- [~] Same fix: check that an older HA (2024.6–2026.11) still loads and links devices (`docs/REGRESSIONS.md` R1 step 3)
- [x] Security review fixes H1–H6 (reconnect backoff, discovery, backup path, URL-encoded firmware version, reauth flow, config-flow errors) — in 2.6.2; JC confirmed it loads and runs on HA 2026.12 with no errors (2026-12-04)
- [~] Still to check on a device (`docs/REGRESSIONS.md` R2): hub offline → retries slow to once a minute; PIN changed on device → re-login prompt; Backup button; firmware install from HA
- [~] Review findings: silent backup/install failures and divide-by-zero in `update.py`; Reboot button version check (`button.py:55`); blocking `os.listdir` in `get_backups` (no callers; documented as executor-only); SSDP declared without handler; `hass.data` → `entry.runtime_data`; HTTP request timeouts; reauth when the hub adds a PIN after setup; clean unload order — code done 2026-12-04, imports cleanly on HA 2026.12.0 with no warnings, ruff + pytest pass; needs JC's one test on HA with a hub on current firmware
- [x] Verified hub identity, HA side (dormant until firmware supports it): key pinning, signed challenge on discovery host change, `tests/test_identity.py` passing (2026-12-04, `docs/plans/device-identity.md`)
- [~] Verified hub identity, firmware side (`jcvsite/ESPSomfy-RTS`): P-256 key in NVS, `idKey` in `/discovery`, `GET /identity?nonce=` — built on firmware branch `security-hardening` (2026-12-04), unreleased until a device test; then run `docs/REGRESSIONS.md` R3
- [~] Log in again on HTTP 401 (fetch a new `apikey` and retry once) instead of only at setup — code done 2026-12-04 (`ESPSomfyAPI._api`); verify with `docs/REGRESSIONS.md` R4. **Must be released before** the firmware switches to a random token secret (firmware TODO F5).
- [x] Multi-NIC support on Home Assistant: Automatic probing + Manual/Automatic NIC selector in setup & Configure (`SO_BINDTODEVICE` HTTP/WebSocket binding, `network_bind.py`, en/ar/de/es/fr translations, `tests/test_network_bind.py` passing) — in 2.6.3; JC tested and confirmed fully working on dual-NIC Proxmox HA (2026-12-25)
- [ ] Add an automated test suite (`pytest-homeassistant-custom-component`) so fixes like the one above get regression tests
