DJI RC-N1 as a gamepad for simulators
===============

Connects a DJI RC-N1 remote controller (RC231) to a Windows PC as an Xbox 360 gamepad,
so you can fly drone / FPV simulators with it.

<img height="400" src="DJI-RC-N1-Remote-Controller.png" width="400"/>

- Tested with the RC-N1 of a DJI Mini 3 Pro in Uncrashed: FPV Drone Simulator
- The original project confirmed the DJI Mavic 3 RC231 with
  [DCL - The Game](https://store.steampowered.com/app/964570/DCL__The_Game/)
- For Mavic Mini take a look at [justin97530/miniDjiController](https://github.com/justin97530/miniDjiController)
- For DJI Mini 2 take a look at [usatenko/DjiMini2RCasJoystick](https://github.com/usatenko/DjiMini2RCasJoystick)
- For DJI Phantom 3 take a look at [mishavoloshchuk/mDjiController](https://github.com/mishavoloshchuk/mDjiController)

```
  ┌──────────────────────────────────────────────────────────────┐
  │  DJI RC-N1  ►  Xbox 360 gamepad                      v3.1.0  │
  └──────────────────────────────────────────────────────────────┘

   ●  Virtual gamepad     ready (Xbox 360)
   ●  RC-N1 controller    connected on COM4 · 232 reads/s
   ●  Smoothing           16 ms, prediction 0.5

   Left stick                       Right stick
   ↔ ├─────────█─────────┤    0 %   ↔ ├─────────┼────█────┤  +50 %
   ↕ ├──────█──┼─────────┤  -27 %   ↕ ├─────────█─────────┤    0 %

   Camera wheel      [ B ]  [ Y ]   gamepad buttons

   Keep this window open and start your simulator. Quit: Ctrl+C.
   Before flying the real drone, switch the controller off and on.
```

Installation
-----------------------------------------------------------------------------
1. Install [DJI Assistant 2 (Consumer Drones Series)](https://www.dji.com/downloads/softwares/dji-assistant-2-consumer-drones-series)
   and close it again. It is only needed for its USB driver.
2. Install [Python 3](https://www.python.org/downloads/) (tick "Add python.exe to PATH").
3. Install the packages: `pip install -r requirements.txt`
   (`vgamepad` starts the installer of the ViGEmBus driver for the virtual gamepad).

Usage
-----------------------------------------------------------------------------
1. Power on the RC-N1 and connect its **bottom** USB-C port to the PC.
2. Run `start.bat`.
3. Start your simulator and pick the Xbox 360 controller.

The program finds the controller by itself. It may be started before the controller is
connected: it waits for it. When the controller is unplugged or switched off, the sticks
are released for the game and the program connects again as soon as the controller is back.

The camera wheel presses the gamepad buttons B and Y (in DCL: recover drone / restart race).

![](control.png)

The window is in Czech on a Czech Windows and in English otherwise (`--lang cs` / `--lang en`).

Options
-----------------------------------------------------------------------------
Options go after `start.bat`, for example `start.bat --smooth 25 --predict 0`.

| Option | Default | Meaning |
|---|---|---|
| `-s`, `--smooth MS` | `16` | Glide between the stick positions of the RC over this many milliseconds. `0` = off. |
| `-P`, `--predict X` | `0.5` | `0`..`1`: aim ahead of the last reported position to make up for the delay of smoothing. `0` = off. |
| `-p`, `--port COMx` | automatic | Use this serial port instead of looking for the controller. |
| `--lang cs\|en` | by Windows | Language of the window. |
| `--plain` | | Plain text output, no colours and no live stick display. |
| `-l`, `--log` | | Write one CSV row per stick packet into `logs/`, for diagnosing stutter. |
| `--test-deadzone` | | Measure whether the game ignores small stick movements (see the comment in `main.py`). |

Why smoothing: the RC-N1 reports a new stick position only every 25 ms (40 times per second),
so a game would see the sticks move in steps. The program glides between these steps and
updates the gamepad about 500 times per second. Prediction removes most of the delay this
causes, at the price of a short overshoot when a stick stops abruptly.
For the smoothest (but slightly later) sticks use `--smooth 25 --predict 0`.

What is sent to the controller
-----------------------------------------------------------------------------
Only two commands of DJI's DUML protocol: "simulator mode on" (`0x06 / 0x24`) and
"read stick positions" (`0x06 / 0x01`), and only on the serial port named
"... USB VCOM For Protocol". Nothing is written to the controller's settings or firmware.
Switch the controller off and on before you fly the real drone again.

Troubleshooting
-----------------------------------------------------------------------------
| The window says | What to do |
|---|---|
| looking for the controller | Power on the RC-N1 and use its bottom USB-C port. Install DJI Assistant 2 if you never did. ![](connect.png) |
| DJI device without a "For Protocol" port | The USB driver is missing: install DJI Assistant 2 (Consumer Drones Series), close it and plug the controller in again. |
| port COMx is used by another program | Close DJI Assistant 2. Only one program can use the port. |
| COMx does not answer | Switch the controller off and on and plug it in again. |
| The ViGEmBus driver ... is not installed | Install [ViGEmBus](https://github.com/nefarius/ViGEmBus/releases) and start again. |

Settings used in DCL - The Game:

    Preset:
    Mode 2
    Acro
    Zero throttle at stick center

![](preset1.png)
![](preset2.png)

Versions
-----------------------------------------------------------------------------
V3.1.0 (this fork)
 - finds the controller by itself, waits for it and reconnects
 - new window with a live display of the sticks, in Czech or English
 - every stick change is sent to the gamepad at once (was 10 times per second)
 - smoothing and prediction between the 25 ms steps of the RC
 - packets from the RC are checked (header and CRC)
 - timing log and dead zone test

V3.0.0 (26.09.2023)
 - critical fix, com port open error on some PC's

Original project
-----------------------------------------------------------------------------
This is a fork of the DJI RC-N1 simulator project. Support for its author:

<img height="558" src="btc.jpg" width="400"/>

<img height="450" src="monoQR.jpg" width="400"/>

- https://send.monobank.ua/jar/87uNmHPh5v
- https://www.buymeacoffee.com/ivanyakymenko
- Telegram: https://t.me/DJI_RC_N1_SIMULATOR_FLY_DC
