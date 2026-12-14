# Application baseline

The [original code](../firmware/code.py) is 7,165 bytes. The mounted source was dated April 27, 2023. Its SHA-256 is `ffa65a24f57ad9941d5df97459089fd18c609149e46beceb8800f83e73c17001`.

## Adafruit IO

| Direction | MQTT topic | Behavior |
| --- | --- | --- |
| Subscribe | `<username>/f/neopixel` | Subscribe on each broker connection. Parse the color payload and update the external LED channels and display. |
| Publish | `<username>/f/random` | Send the previous monotonic timestamp about every 10 seconds, beginning at zero. |

The client talks to io.adafruit.com using MQTT. The original program supplies an SSL context but omits the TLS switch. [MiniMQTT 7.3.2](https://github.com/adafruit/Adafruit_CircuitPython_MiniMQTT/blob/7.3.2/adafruit_minimqtt/adafruit_minimqtt.py) defaults to plain TCP on port 1883. The [Adafruit IO wrapper](https://github.com/adafruit/Adafruit_CircuitPython_AdafruitIO/blob/5.6.12/adafruit_io/adafruit_io.py) leaves that setting alone. Credentials and payloads may travel in cleartext. No live traffic was captured. TLS and key rotation remain future work.

The color handler strips the first character of an expected `#RRGGBB` string and converts the remainder from hex. Each channel receives its 8-bit value multiplied by 256, up to 65280. The TFT reports calculated percentages, not measured current. Malformed payloads can raise exceptions or be misinterpreted. The code does not explicitly request a saved feed value or store the last color.

Wi-Fi setup precedes display and PWM initialization. On initial connection failure the application waits 30 seconds and resets. Once connected, [CircuitPython handles Wi-Fi reconnection](https://github.com/adafruit/circuitpython/blob/8.0.5/shared-bindings/wifi/Radio.c). The event loop checks the MQTT connection, calls connect when needed and processes incoming messages. Exceptions escaping this loop also lead to a 30-second delay and reset. Current runtime status was not tested.

## Library inventory

Versions below were read from the installed compiled modules. The [hash manifest](libraries.sha256) identifies exact files.

| Direct import | Version |
| --- | --- |
| Adafruit IO | 5.6.12 |
| MiniMQTT | 7.3.2 |
| Display Text | 2.28.1 |
| ProgressBar | 2.3.9 |

Also present are Display Notification 0.9.13, Display Shapes 2.6.0, DisplayIO FlipClock 1.0.1, DisplayIO Layout 1.19.14, SH1106 1.2.10, SH1107 1.5.10, SSD1305 1.3.9, SSD1306 1.6.0, DisplayIO Types 1.17.0, NeoPixel 6.3.8 and standalone progressbar 2.3.9.

The application imports four settings from secrets.py. All were present and nonempty. settings.toml was empty. No direct import was missing on inspection. Compiled library compatibility and broker access were not tested live.
