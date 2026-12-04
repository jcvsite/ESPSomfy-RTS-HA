# TODO — ESPSomfy-RTS-HA

`[x]` done · `[~]` needs a device / real HA · `[ ]` open

- [x] HA 2026.12 deprecations: `via_device` → `via_device_id`, `async_get_device` → `async_get_device_by_identifier` (2026-12-04; JC confirmed no warnings in the log on HA 2026.12+)
- [x] Same fix: shade / group / room / RF switch devices show "Connected via" the hub on HA 2026.12+ (JC confirmed 2026-12-04)
- [~] Same fix: check that an older HA (2024.6–2026.11) still loads and links devices (`docs/REGRESSIONS.md` R1 step 3)
- [ ] Add an automated test suite (`pytest-homeassistant-custom-component`) so fixes like the one above get regression tests
