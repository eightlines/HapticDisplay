# knob_idf

ESP-IDF 5.5 firmware for the HapticKnob rev 0.1 board (ESP32-C3). Same detents, web page and API as `knob_board`, without the Arduino framework or SimpleFOC.

## Build and flash

In PowerShell, from this folder:

```powershell
. .\idf-terminal.ps1          # once per terminal window: makes idf.py available
idf.py -p COM8 flash monitor
```

`Ctrl+]` closes the monitor. WiFi details come from `.env` in the repo root. The target and settings come from `sdkconfig.defaults`. After that file changes, delete `sdkconfig` and rebuild.

If PowerShell blocks the script, run `Set-ExecutionPolicy -Scope Process Bypass` first. It only affects that window.

## How it is laid out

| File | What it does |
| --- | --- |
| `main/app_main.c` | Startup, the motor task, supply checks, serial commands |
| `main/motor.c` | Field-oriented control, calibration, fault handling |
| `main/detent.c` | How the detents feel |
| `main/board.c` | Pins, PWM, encoder and supply readings |
| `main/settings.c` | Saved settings |
| `main/net.c` | WiFi, fallback access point, `hapticknob.local` |
| `main/web.c`, `main/page.html` | API and web page |
| `test/sim.c` | Motor control tests against a simulated motor, run on a PC |

The motor loop runs 2000 times a second in its own high-priority task. Everything slower runs below it.

## Serial commands

`+` and `-` change the number of detents, `s` turns the motor off, `r` starts it or retries after a fault. The status line also shows the motor loop rate and the longest gap between passes.

## API

| Request | Does |
| --- | --- |
| `GET /api/data` | Position, speed, supply, motor state, `loopHz` and `loopMaxUs` |
| `ws://…/ws` | Live stream, 50 times a second: `t` (ms), `a` (angle, rad), `v` (rad/s), `d` (position number) |
| `GET /api/params` | Current settings, including `endStop` and `reversed` |
| `POST /api/params` | Change settings, as JSON |
| `POST /api/motor?on=1` or `on=0` | Motor on or off |
| `POST /api/north` | Make the present position number 1 |
| `POST /api/reset` | Restore the default feel; keeps position 1 and the direction |

There is no password on the page or the API.

## Limits

The end stop is motor force, not a mechanical stop. It gives a few degrees under a firm push, a strong hand can turn past it, and it only works while the motor is on. Released past the stop, the knob comes back to the end it was pushed from.

The push is capped at 2 V (`MOTOR_MAX_VOLTS` in `main/motor.h`), which suits a 12 V supply limited to 0.3 A.

## Tests

```
gcc -O2 -I main test/sim.c main/motor.c main/detent.c -lm -o sim && ./sim
```
