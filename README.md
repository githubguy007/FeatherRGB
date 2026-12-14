# FeatherRGB

A CircuitPython lighting controller by Jeremy Behrle for the Adafruit ESP32-S3 Reverse TFT Feather and an external RGB LED. The TFT shows the connection, saved picker color, brightness and commanded channel levels. The controller uses MQTT over TLS, remembers settings locally and requests current values from Adafruit IO after reconnecting.

## Dashboard

Create private feeds with these keys in your own Adafruit IO account.

| Feed key | Block | Values |
| --- | --- | --- |
| `neopixel` | Color picker | `#RRGGBB` |
| `feather-brightness` | Slider | 0–100, step 1 |
| `feather-mode` | Slider | 0 Solid, 1 Breathe, 2 Candle, 3 Fireplace, 4 Aurora |
| `feather-speed` | Slider | 3–30, step 1 |
| `random` | Chart or text | Device uptime in seconds, published about every 10 seconds |

Set brightness to zero for initial setup. Black also switches off the output in every mode. Solid and Breathe use the picker color. Candle and Fireplace have warm palettes. Aurora blends blue, turquoise, emerald and violet. At speed 10, Aurora cycles through its palette in 36 seconds. Breathe uses cycles per minute.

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

4. Copy [boot.py](firmware/phase2/boot.py) and then [code.py](firmware/phase2/code.py) to the root of CIRCUITPY. Reset to run the early boot guard. After the first connection attempt the application fades in over one second. It stores settings in the first 26 bytes of microcontroller NVM when available. Allow three seconds for changes to settle before powering down.

## Development and credits

Run `python3 -B -m unittest discover -s tests -v` from the repository root. Tests use simulated hardware and dummy credentials.

The [2023 original](firmware/code.py) and its [baseline notes](docs/application.md) are included for historical comparison only. That version may transmit credentials over plaintext MQTT. Use the files in `firmware/phase2` for deployment.

The firmware retains its MIT headers and credits to Jeremy Behrle, Hugo Dahl, Kattni Rembor and Ladyada for their contributions.
