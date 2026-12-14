# Hardware inventory

Original configuration observed December 13, 2026. The Adafruit Feather ESP32-S3 Reverse TFT enumerated as USB `239a:8124`. The volume was `/Volumes/CIRCUITPY` with 2.3 MiB total and 1.9 MiB free. CircuitPython 8.0.5 was built March 31, 2023. The board ID is `adafruit_feather_esp32s3_reverse_tft`.

## Assignments

| Function | GPIO | Behavior |
| --- | --- | --- |
| External enable | D10 / 10 | Configured as output, driven high |
| Red | D11 / 11 | 20 kHz PWM, initially zero |
| Green | D12 / 12 | 20 kHz PWM, initially zero |
| Blue | D13 / 13 | 20 kHz PWM, initially zero, shared with onboard red LED |
| TFT CS, DC, reset, backlight | 42, 40, 41, 45 | CircuitPython board display |
| SPI MOSI, SCK, MISO | 35, 36, 37 | Shared display bus |
| TFT and STEMMA QT power | 7 | Board managed |
| NeoPixel data and power | 33, 21 | Board status pixel, application control commented out |
| D0 / BOOT | 0 | Active low, no application assignment |
| D1 and D2 | 1, 2 | Active high, no application assignments |

The built-in ST7789 display is 240 × 135. Three 200 × 30 progress bars start at x=20 and y=10, 50 and 90. Labels use terminalio.FONT at scale 2.

## Expansion candidates

[Phase 1 circuit review](phase-1.md) strongly matches the Prop-Maker FeatherWing. Jeremy confirmed USB-C-only power and prior operation of all three colors. Treat D5, D6, D9, A0 and I²C as potentially shared.

The program leaves D5, D6 and D9 unused. A0 through A5 map to GPIO 18, 17, 16, 15, 14 and 8. SDA/SCL use GPIO 3/4 and RX/TX use GPIO 38/39. Physical availability has not been tested. No bus scans were performed.

Jeremy described a standalone high-power LED on a heatsink. The source describes a 3 W RGB LED. The photos match a common-anode star board on a heatsink. Exact component ratings and operating current remain unverified. Software settings alone cannot establish these properties.

Sources include [Adafruit pinout](https://learn.adafruit.com/esp32-s3-reverse-tft-feather/pinouts), [CircuitPython pin aliases](https://github.com/adafruit/circuitpython/blob/8.0.5/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/pins.c), [display](https://github.com/adafruit/circuitpython/blob/8.0.5/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/board.c) and [SPI](https://github.com/adafruit/circuitpython/blob/8.0.5/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/mpconfigboard.h).
