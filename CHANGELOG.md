# Changelog

## 1.0.0 - 2026-12-06
- First release: `back_fan_split` Klipper extras module for the Creality K2 Pro rear exhaust fans (K2 / K2 Plus not tested).
- Automatic mode at every print start/resume from the Creality Print G-code summary (`activate_air_filtration` of the filaments actually used).
- `BACK_FAN_MODE` / `BACK_FAN_STATUS` console commands, mode kept across restarts.
- Windows installer with config check, backup, pin test, check and uninstall.
- Offline test against the printer's real `multi_pin.py`.
