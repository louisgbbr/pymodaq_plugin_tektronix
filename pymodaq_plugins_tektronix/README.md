# pymodaq_plugins_keysight

PyMoDAQ actuator plugin for the **Keysight / Agilent E8257D** PSG Signal Generator.

## Instruments

| Plugin class | Scanned axis | Fixed parameters |
|---|---|---|
| `DAQ_Move_E8257D` | Frequency (Hz) | Power (dBm), RF on/off |

## Installation

```bash
pip install -e .
```

Or copy the `src/pymodaq_plugins_keysight` folder into your existing plugin package.

## Hardware setup

1. Connect the E8257D to your PC via a **null-modem RS-232 cable**.
2. On the instrument front panel: **Utility → GPIB/RS-232 LAN → RS-232 Setup**
   - Set baud rate (default: **57600**)
   - Make sure the interface is set to **RS-232** (not GPIB)

## Settings

| Parameter | Description |
|---|---|
| COM port | e.g. `COM5` on Windows, `/dev/ttyUSB0` on Linux |
| Baud rate | Must match the instrument (57600 recommended) |
| Power (dBm) | Fixed output power – applied at init, live-editable |
| RF output ON | Turn the RF output on/off at init |
| Min / Max freq | Soft limits for the frequency axis |

## Scanning in PyMoDAQ

- Add a **DAQ_Move / E8257D** module as your actuator.
- The frequency is the scanned axis (units: Hz).
- Power stays fixed at whatever value you set in the settings tree (and can be changed live without re-initialising).
