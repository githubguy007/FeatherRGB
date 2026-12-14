# First startup and troubleshooting

## Before connecting the LED

1. Check the [hardware and wiring](../hardware/README.md). For a new assembly, start with the external emitter disconnected. A saved setting can turn the output on even without Wi-Fi.
2. Connect USB and check `boot_out.txt` for `adafruit_feather_esp32s3_reverse_tft`. Several boards use the same CIRCUITPY volume name. Save a private copy of the entire volume, including hidden files, before editing it.
3. Follow [installation](../README.md#installation). The tested build used CircuitPython 8.0.5, MiniMQTT 7.3.2, Display Text 2.28.1 and ProgressBar 2.3.9. Use compatible dependencies. The current app uses MiniMQTT directly. The old Adafruit IO wrapper is only part of the historical baseline.
4. Set the dashboard to Solid, brightness 0 and picker black. Release D0 and reset. Check the TFT for WiFi ON and IO ON. Confirm brightness 0%, black and zero channel duties. Allow any SYNC or save marker to clear.
5. Disconnect USB before connecting the verified LED assembly. Keep the emitter pointed away from eyes. A brief lime flash was observed before Python took control on reset. The boot guard and one-second fade cannot guarantee darkness during this interval.

## Functional checks

| Action | Expected result |
| --- | --- |
| With the emitter attached and ratings verified, select Solid and a single primary at low brightness. Try `#FF0000`, `#00FF00` and `#0000FF` separately | The corresponding TFT bar and external color agree. The onboard red indicator may follow the blue channel because D13 is shared |
| Tap D0 twice with a nonblack color | Off, then the previous nonzero brightness |
| Tap D1, then hold D1 | Next mode, then previous mode. Confirm the mode slider follows |
| Tap D2, then hold D2 briefly | Brightness rises by five points, then decreases. Release to stop dimming |
| Hold D1 and D2 together for 1.5 seconds | Address, port and PIN appear. Follow [phone setup](../README.md#local-phone-controls). Close access with the same gesture |
| Wait at least three seconds after the last change, then restart with D0 released | The controller loads local settings and requests the latest feed values. A connected dashboard can override saved settings |

The bars show PWM commands. They cannot measure current, temperature or light output. Stop testing if the hardware overheats, resets under load or displays an unexpected color. Disconnect power before checking the wiring.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No CIRCUITPY | Try a known data cable and release D0 before reset. Confirm the board identity before any firmware work |
| Missing module on USB serial | Check the root files and matching CircuitPython library versions in `lib/`. Keep `phone.py` beside `code.py` |
| WiFi OFF | Check the local secrets dictionary and network availability. The controller retries automatically |
| WiFi ON, IO OFF | Check Adafruit IO credentials, broker access on TLS port 8883 and the USB serial retry messages |
| IO ON but no response | Confirm exact [feed keys](../README.md#dashboard). Check the uptime feed for updates about every ten seconds |
| Bars at zero | Check brightness and the picker. Black disables all five modes |
| Bars moving but no light | Disconnect power and inspect headers, switched +, channel continuity and LED compatibility. See [wiring](../hardware/README.md#wiring) |
| Phone page unavailable | Reopen pairing and use the displayed IP with HTTP and port 8080. Confirm both devices are on a trusted network allowing peer traffic. Use Refresh settings after external changes |
| RAM or PWM FAULT | RAM means at least one setting cannot persist. A PWM fault latches power off. Inspect the hardware and serial error before restarting |

## Recovery and privacy

Preserve the current volume separately before restoring a known working set. Restore compatible libraries and local configuration, then boot.py, phone.py and code.py last. A filesystem backup excludes the interpreter, nonvolatile settings and Adafruit IO feeds. Check the dashboard before reconnecting the LED. Never publish secrets.py, raw logs, pairing screenshots or dashboard exports.
