# TODO — ESPSomfy-RTS-HA

`[x]` done · `[~]` needs a device / real HA · `[ ]` open

- [x] HA 2026.12 deprecations: `via_device` → `via_device_id`, `async_get_device` → `async_get_device_by_identifier` (2026-12-04; JC confirmed no warnings in the log on HA 2026.12+)
- [x] Same fix: shade / group / room / RF switch devices show "Connected via" the hub on HA 2026.12+ (JC confirmed 2026-12-04)
- [~] Same fix: check that an older HA (2024.6–2026.11) still loads and links devices (`docs/REGRESSIONS.md` R1 step 3)
- [~] Security review fixes H1–H6 (reconnect backoff, discovery host spoofing, backup path, URL-encoded firmware version, reauth flow, config-flow errors) — code done 2026-12-04; verify with `docs/REGRESSIONS.md` R2
- [ ] Review findings still open: silent backup/install failures and divide-by-zero in `update.py`; Reboot button version check (`button.py:55`); blocking `os.listdir` in `get_backups`; SSDP declared without handler; `hass.data` → `entry.runtime_data`; HTTP request timeouts
- [x] Verified hub identity, HA side (dormant until firmware supports it): key pinning, signed challenge on discovery host change, `tests/test_identity.py` passing (2026-12-04, `docs/plans/device-identity.md`)
- [ ] Verified hub identity, firmware side (`jcvsite/ESPSomfy-RTS`): P-256 key in NVS, `idKey` in `/discovery`, `GET /identity?nonce=` — then run `docs/REGRESSIONS.md` R3
- [ ] Log in again on HTTP 401 (fetch a new `apikey` and retry once) instead of only at setup. **Needed before** the firmware switches to a random token secret (firmware TODO F5), or HA control breaks when hubs auto-update.
- [ ] Add an automated test suite (`pytest-homeassistant-custom-component`) so fixes like the one above get regression tests
