# K2 Pro back fan split: filtered exhaust really goes through the filter

**English** · [Türkçe](README.tr.md)

> ⚠️ **Which printers?** This was found, built and tested on a **Creality K2 Pro** only.
> The **K2** and the **K2 Plus** very likely have the same problem, but **we could not confirm it**.
> We hope the solution works on them too, but **we had no chance to test it there**.
> The installer checks the printer config first and stops without changing anything if it is different. If you try it on a
> K2 or K2 Plus, please tell us the result in an [issue](https://github.com/biycash/k2-back-fan-split/issues),
> whether it worked or not.

The Creality K2 Pro has **two exhaust fans at the back**: one blows through the **filter**, the other goes **straight out**.
In the stock firmware both are wired to **one software channel**, so they always run together. Whenever the
back fan runs, part of the chamber air (ABS/ASA fumes included) leaves the printer **without passing through the filter**.

This small Klipper add-on splits the two fans:

| Print uses... | Filtered fan | Unfiltered fan |
|---|---|---|
| at least one filament with **"Activate air filtration"** ticked in Creality Print | runs | **stays off** |
| no such filament (e.g. PLA, PETG, TPU) | runs | runs (stock behaviour) |

The choice is automatic at every print start and resume. You do nothing else on the printer.

> Tested on a **K2 Pro** (firmware of December 2026). Not tested on the K2 or the K2 Plus (see the note at the top).
> Run the pin test (below) once in any case.

---

## The problem in detail

Stock `printer.cfg` on the K2 Pro:

```ini
[multi_pin chassis_fan]
pins: PB1,PB3          # PB1 = filtered fan, PB3 = unfiltered fan (checked by a pin test)
[output_pin fan1]      # "Back fan" on the screen, M106 P1 from the slicer
pin: multi_pin:chassis_fan

[multi_pin filter_fan]
pins: PB1,PB3
[temperature_fan chamber_fan]   # chamber thermostat used by M141/M191 at 40 °C or below
pin: multi_pin:filter_fan
```

Both the **back fan** (M106 P1) and the **chamber thermostat** drive PB1 and PB3 at the same time and at the same speed.

**What this means**

- When you print ABS/ASA/PC/nylon and Creality Print turns on the exhaust ("Activate air filtration": `M106 P1 S…` during
  and after the print), **the unfiltered fan runs as well**. The air it blows out has not passed through the filter.
- The unfiltered path has no filter resistance, so it probably moves **more** air than the filtered one. Likely more than
  half of the exhausted fumes (styrene, VOCs, ultrafine particles) go straight into the room.
- The filter cartridge does far less than you expect.

## How it works (simple version)

1. Creality Print writes a summary at the end of every G-code file, for example:
   ```
   ; filament used [mm] = 0.00, 1449.73, 33.10
   ; activate_air_filtration = 0,1,0
   ```
2. When a print **starts or resumes**, the add-on reads these two lines. Only filaments that are **really used**
   (amount > 0) count. Filaments that sit in the project but do not print are ignored.
3. If **any** used filament has air filtration ticked, the mode becomes **filtered**: the unfiltered fan is held at 0,
   and the filtered fan gets the requested speed. Otherwise the mode is **both** (stock).
4. The mode **stays after the print ends**, so the post-print exhaust of an ABS job also goes through the filter. It
   changes only at the next print start, and it survives restarts.

The same rule covers the chamber thermostat (M141 at 40 °C or below). In a filtered print it only uses the filtered
fan.

The Fluidd/Mainsail console shows the decision at every print start:
```
back_fan_split: mode filtered (auto: Part_ABS_2h.gcode - used filaments [2], air filtration on: [2])
back_fan_split: mode both (auto: Bracket_PLA_1h.gcode - used filaments [3], air filtration on: none)
```

## Slicer setup (Creality Print / OrcaSlicer)

In the **filament settings** of the materials that need filtering (ABS, ASA, PC, PA …), tick **"Activate air
filtration"**. The option sits with the exhaust fan settings in the cooling section. Also set the two exhaust speeds
("during print" / "complete print"). Leave it off for PLA/PETG/TPU.

That is all. The add-on uses the same setting, so "air filtration" now also means "use **only** the filtered outlet".

## Install (Windows, easy way)

You need:
- **Root access:** on the printer screen open **Settings → Root account information**, tick the box, wait about
  30 seconds, press OK. The root password is shown there.
- The printer's **IP address** (Settings → Network).
- The printer must be **idle** (not printing). The install restarts Klipper (FIRMWARE_RESTART).

Steps:
1. Download this repository (**Code → Download ZIP**) and unzip it.
2. Double-click **`Install-BackFanSplit.cmd`**.
   - If Windows says "Windows protected your PC": **More info → Run anyway**.
   - On the first run answer `Y` to install the **Posh-SSH** module (needed for SSH).
   - Enter the IP address and the root password. The password is not shown while typing and is never saved.
3. The installer:
   - checks that `printer.cfg` has the expected `[multi_pin chassis_fan]` / `[multi_pin filter_fan]` sections;
     if not, it **stops without changing anything**;
   - copies `back_fan_split.py` to `/usr/share/klipper/klippy/extras/` and verifies the md5;
   - writes `/mnt/UDISK/printer_data/config/back_fan_split.cfg`;
   - adds `[include back_fan_split.cfg]` to `printer.cfg` after a backup (`printer.cfg.bak_<date>_bfsplit`);
   - restarts Klipper and shows the status;
   - offers the **pin test**.

Other buttons:
- `Check-BackFanSplit.cmd` shows the state and changes nothing.
- `PinTest-BackFanSplit.cmd` runs the pin test again.
- `Uninstall-BackFanSplit.cmd` removes everything; both fans run together again.

### Pin test (do it once)

The test sets mode FILTERED and runs the back fan at 100 %. Look at the back of the printer: air must come **only
from the filtered outlet**. If it comes from the other one, your printer has the pins the other way round. Install
again with:

```
Install-BackFanSplit.cmd -UnfilteredPin PB1
```

Manual pin test from the console: `BACK_FAN_MODE MODE=FILTERED`, then `SET_PIN PIN=fan1 VALUE=255`, look, then
`SET_PIN PIN=fan1 VALUE=0` and `BACK_FAN_MODE MODE=BOTH`.

## Manual install (Linux / macOS / any SSH client)

```sh
# from the repository folder, printer idle
scp extras/back_fan_split.py root@PRINTER_IP:/usr/share/klipper/klippy/extras/
scp config/back_fan_split.cfg root@PRINTER_IP:/mnt/UDISK/printer_data/config/
ssh root@PRINTER_IP
cd /mnt/UDISK/printer_data/config
cp -p printer.cfg printer.cfg.bak_bfsplit
sed -i '/^\[include motor_control.cfg\]/a [include back_fan_split.cfg]' printer.cfg
grep -n 'back_fan_split' printer.cfg      # must show exactly one include line
```
Then send `FIRMWARE_RESTART` from the console and check `BACK_FAN_STATUS`. If your `printer.cfg` has no
`[include motor_control.cfg]` line, put `[include back_fan_split.cfg]` anywhere **above** the `#*# SAVE_CONFIG` block.

## Console commands

| Command | What it does |
|---|---|
| `BACK_FAN_STATUS` | Shows the state. Expected: `patched=True print_start_hook=True … unfiltered_pin=PB3` |
| `BACK_FAN_MODE MODE=FILTERED` | Unfiltered fan off now. Lasts until the next print start or resume. |
| `BACK_FAN_MODE MODE=BOTH` | Stock behaviour now. Lasts until the next print start or resume. |
| `BACK_FAN_MODE MODE=AUTO` | Decides again from the current (or last) print file. |

## After a firmware update ⚠️

Creality firmware updates can replace the Klipper folder. Then:
- If `back_fan_split.py` is gone but `[include back_fan_split.cfg]` is still in `printer.cfg`, **Klipper does not start**
  ("Section 'back_fan_split' is not a valid config section"). Run `Install-BackFanSplit.cmd` again, which puts the
  file back. Or delete the include line.
- If the include line or the .cfg is gone, the add-on is just off (both fans together). Run `Check-BackFanSplit.cmd`
  and install again.
- After every update `BACK_FAN_STATUS` should show `patched=True print_start_hook=True`. If not, Creality changed
  `multi_pin.py` or `print_stats.py`. Look for `back_fan_split:` warnings in `klippy.log`.

## Good to know

- **No change to Creality files.** The add-on wraps the two existing `multi_pin` objects at runtime. Stock sections
  stay as they are, and removing the include line brings back stock behaviour.
- **Less airflow in filtered mode.** Only one fan exhausts, so the chamber stays a bit warmer. That is usually welcome
  with ABS/ASA.
- **No fan error.** On the K2 Pro the fan speed monitoring (`fan_feedback`) watches the chamber heater fans, not the
  rear fans, so holding the unfiltered fan at 0 does not trigger an error. If your model reports a fan error, uninstall
  and open an issue.
- **Files without the summary lines** (other slicers, very old files) run in mode **both**.
- **Timing safety.** Each MCU pin has its own command queue. The add-on keeps its extra commands at least 0.1 s after
  the previous command on that pin, so commands never go out of order. That would otherwise stop the printer
  with an MCU error.
- **State file:** `/mnt/UDISK/printer_data/back_fan_split_state.json`.

## Offline test

`tests/back_fan_split_test.py` loads the printer's **real** `multi_pin.py` with fake MCU pins and checks the mode logic,
the pin values, the command order and the last 15 G-code files on the printer. It runs in a separate Python
process and does not touch the running Klipper:

```sh
mkdir -p /tmp/bfst
# copy extras/back_fan_split.py and tests/back_fan_split_test.py into /tmp/bfst
python3 /tmp/bfst/back_fan_split_test.py     # last line: RESULT PASS
rm -rf /tmp/bfst
```

## Contact

Questions, results from a K2 / K2 Plus, or problems: open an [issue](https://github.com/biycash/k2-back-fan-split/issues)
or write to **akyay.enes@gmail.com**.

## Disclaimer

This is a community project. It is not made or supported by Creality. You change your printer's firmware
configuration at your own risk. The installer takes a backup of `printer.cfg`, and the uninstaller restores stock
behaviour.

## License

GPL-3.0, the same license as Klipper. See [LICENSE](LICENSE).
