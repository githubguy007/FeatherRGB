# FeatherRGB

A CircuitPython lighting controller by Jeremy Behrle for the Adafruit ESP32-S3 Reverse TFT Feather and an external RGB LED. The TFT shows the connection, saved picker color, brightness and commanded channel levels. The controller uses MQTT over TLS, remembers settings locally and requests current values from Adafruit IO after reconnecting.

## Build guide

1. [Identify the parts and wire the LED](hardware/README.md). Check the driver, polarity and cooling before applying power.
2. [Create the dashboard](#dashboard) and [install the firmware](#installation). The active files are in `firmware/phase2/`, including the Phase 5 phone interface.
3. [Check the first startup and troubleshoot](docs/commissioning.md), then try the [buttons](#physical-controls) and [local phone controls](#local-phone-controls).

The [original application notes](docs/application.md) and [early hardware review](hardware/phase-1.md) document the 2023 baseline and subsequent inspection.

## Dashboard

Create private feeds with these keys in your own Adafruit IO account.

| Feed key | Block | Values |
| --- | --- | --- |
| `neopixel` | Color picker | `#RRGGBB` |
| `feather-brightness` | Slider | 0–100, step 1 |
| `feather-mode` | Slider | 0 Solid, 1 Breathe, 2 Candle, 3 Fireplace, 4 Aurora, 5 Welding |
| `feather-speed` | Slider | 3–30, step 1 |
| `random` | Chart or text | Device uptime in seconds, published about every 10 seconds |

Set brightness to zero for initial setup. Black also switches off the output in every mode. Solid and Breathe use the picker color. Candle and Fireplace have warm palettes. Aurora blends blue, turquoise, emerald and violet. At speed 10, Aurora cycles through its palette in 36 seconds. Breathe uses cycles per minute.

### Welding

**This effect includes rapid flashes.** Start at low brightness. At speed 10, a dim amber work light glows for 3–8 seconds. Two quick strikes lead into 1–3 seconds of blue-white flicker. Orange sparks fade to red, then the light goes dark for a variable pause. Speed 5 doubles these times.

To upgrade, back up the board, copy the updated `phone.py` and then `code.py` from [firmware/phase2](firmware/phase2), and refresh the phone page. Set the Adafruit IO `feather-mode` slider to **0–5** with step **1**. Select **5 Welding** on the dashboard, choose **Welding** on the phone, or tap D1 once from Aurora.

## Physical controls

| Button | Tap | Hold for 0.7 seconds |
| --- | --- | --- |
| D0 | Toggle zero and the previous nonzero brightness | Select Solid |
| D1 | Next mode | Previous mode |
| D2 | Raise brightness by 5 percentage points | Lower by 5 points, repeating every 0.3 seconds |

The [Reverse TFT Feather buttons](https://learn.adafruit.com/esp32-s3-reverse-tft-feather/pinouts) use active-low D0 and active-high D1/D2. Release D0 before reset because it also selects the bootloader. A black picker keeps the output off even if brightness is raised. If no earlier nonzero brightness is stored, the fallback is 10%.

The TFT shows WiFi and IO independently, mode, master brightness, speed, picker RGB and animated channel duties. SYNC means local changes await acknowledgment. An asterisk indicates a pending save. RAM indicates unavailable persistence for at least one setting.

Button changes take effect locally. They publish to feather-brightness and feather-mode over the existing TLS connection. Rapid actions coalesce, with at least three seconds between control publications. Unacknowledged local values take precedence over incoming values for that field and retry after eight seconds. Other feeds continue to synchronize. Network connection attempts can temporarily delay handling of queued button events.

NVM bytes 26–34 store a checked FKEY1 record with the previous nonzero brightness and pending values when space is blank or owned. Allow three seconds for saves. Local off is recorded immediately when possible.

## Local phone controls

Phone access starts off. On trusted Wi-Fi, hold D1 and D2 together for 1.5 seconds. The TFT shows the IP address at 2× or 3× scale, port 8080 and a six-digit PIN at 4× scale. From a phone on the same network, open `http://<address>:8080/` using the displayed address. Enter the PIN to return the TFT to the lighting dashboard with a PHONE indicator.

The page controls power, mode, brightness, speed and color. Use Refresh settings to see changes made elsewhere. Local commands work without an Adafruit IO connection. Network retries can briefly delay responses. Pending color and speed changes remain queued in RAM until confirmed or restarted.

**Use only on trusted networks.** HTTP sends the temporary PIN and commands unencrypted. Keep port 8080 off the public internet. Hold D1 and D2 again to stop the service. It also closes after ten minutes without authenticated requests, five failed PIN attempts, an IP change or a restart. Reopen it to generate a new PIN.

## Installation

1. Back up the board privately. Check the [pin assignments](hardware/README.md) and [driver notes](hardware/phase-1.md). This project uses D10 for power and D11–D13 for 20 kHz RGB PWM. The external driver and LED current limits have not been measured. Full brightness allows all channels to run near full duty. A momentary flash can occur during reset before CircuitPython takes control.
2. The tested board runs CircuitPython 8.0.5. Install compatible versions of MiniMQTT, Display Text and ProgressBar with their dependencies in `CIRCUITPY/lib`. See the [library inventory](docs/application.md#library-inventory).
3. Create `secrets.py` directly on CIRCUITPY with this dictionary. Fill in the empty strings locally. Keep this file and all dashboard exports out of Git.

```python
secrets = {
    "ssid": "",
    "password": "",
    "aio_username": "",
    "aio_key": "",
}
```

4. Copy [boot.py](firmware/phase2/boot.py) and [phone.py](firmware/phase2/phone.py), then [code.py](firmware/phase2/code.py) to the root of CIRCUITPY. Reset to run the early boot guard. After the first connection attempt the application fades in over one second. It stores settings in the first 35 bytes of microcontroller NVM when available. Allow three seconds for changes to settle before powering down.

## Development and credits

Run `python3 -B -m unittest discover -s tests -v` from the repository root. Tests use simulated hardware and dummy credentials.

The [2023 original](firmware/code.py) and its [baseline notes](docs/application.md) are included for historical comparison only. That version may transmit credentials over plaintext MQTT. Use the files in `firmware/phase2` for deployment.

The firmware retains its MIT headers and credits to Jeremy Behrle, Hugo Dahl, Kattni Rembor and Ladyada for their contributions.
