# FeatherRGB hardware setup

The tested build uses a USB-powered Adafruit ESP32-S3 Reverse TFT Feather and a single high-power RGB emitter mounted on a heatsink. The photographed driver layout closely matches the Prop-Maker FeatherWing. Its exact revision, the emitter part number and the current through each channel remain unverified. The following wiring applies to the [Adafruit Prop-Maker reference design](https://learn.adafruit.com/adafruit-prop-maker-featherwing/pinouts).

## Parts

| Qty | Part | Check before assembly |
| --- | --- | --- |
| 1 | [ESP32-S3 Reverse TFT Feather](https://learn.adafruit.com/esp32-s3-reverse-tft-feather/pinouts) | USB-C, 240 × 135 TFT and three user buttons. Board ID `adafruit_feather_esp32s3_reverse_tft` |
| 1 | [Prop-Maker FeatherWing, PID 3988](https://www.adafruit.com/product/3988) or verified equivalent | Confirm the PWR and RGB assignments and the four labeled LED pads |
| 1 | Four-wire, common-anode RGB power LED on a heatsink | Check channel current, voltage and cooling requirements against the driver and supply. See the [driver review](phase-1.md) |
| 1 set | Matching Feather headers, four insulated leads and strain relief | Check header orientation and clearance under the Wing |
| 1 | USB-C data cable and suitable USB supply | Use a data connection for CIRCUITPY. The tested build has no battery or auxiliary supply |

## Wiring

Disconnect all power before soldering or checking continuity. Keep the LED on its heatsink. **Never drive the high-power emitter directly from a GPIO.** D10–D13 carry control signals into the driver. The four LED wires connect to the Wing's 3 Watt LED pads. The separate three-pin NeoPixel connector serves a different device.

```text
Feather headers      Prop-Maker FeatherWing           RGB star
D10 ── enable ─────► PWR ── switched supply ── + ───► common +
D11 ── red PWM ────► red driver ────────────── R ───► R−
D12 ── green PWM ──► green driver ──────────── G ───► G−
D13 ── blue PWM ───► blue driver ───────────── B ───► B−
GND ──────────────── GND through the headers
```

1. Align the two boards by matching their printed pin names, including GND and USB. Seat or solder both header rows with the display and buttons accessible.
2. Identify the LED common positive and the three channel pads from their markings or datasheet. Trace each lead end to end with the assembly unpowered. Wire colors on the photographed assembly are ambiguous.
3. Use the **pad labels** in the diagram. Physical pad order can differ from the diagram. The common lead goes to the Wing's switched + output. The three channel returns go individually to R, G and B.
4. Check for solder bridges, exposed conductors and unintended contact with the heatsink. Secure the cable. Verify current limits and the available USB budget before connecting the emitter. Leave it disconnected if the parts are uncertain.
5. Follow the [installation instructions](../README.md#installation) and [first-start checklist](../docs/commissioning.md). Keep the existing working wiring intact when updating software.

The Wing shares the switched supply with its audio and NeoPixel outputs. Turning off the light can also remove power from those loads. The firmware has no combined PWM cap. Low duty reduces average output and cannot establish the peak current through an LED.

## Assignments

| Function | GPIO | Behavior |
| --- | --- | --- |
| External enable | D10 / 10 | Low during application startup and when all channels are off. High enables the Wing rail |
| Red | D11 / 11 | 20 kHz PWM, initially zero |
| Green | D12 / 12 | 20 kHz PWM, initially zero |
| Blue | D13 / 13 | 20 kHz PWM, initially zero, shared with onboard red LED |
| TFT CS, DC, reset, backlight | 42, 40, 41, 45 | CircuitPython board display |
| SPI MOSI, SCK, MISO | 35, 36, 37 | Shared display bus |
| TFT and STEMMA QT power | 7 | Board managed |
| NeoPixel data and power | 33, 21 | Board status pixel, unused by lighting effects |
| D0 / BOOT | 0 | Active low. Tap for power, hold for Solid |
| D1 and D2 | 1, 2 | Active high. D1 selects mode, D2 adjusts brightness. Hold both for phone access |

The built-in ST7789 display is 240 × 135. The current controller uses `board.DISPLAY`. Two status lines sit above three 160 × 20 PWM bars. The pairing screen temporarily replaces the dashboard. The display and buttons are built in and need no jumper wires.

## Expansion candidates

[Phase 1 circuit review](phase-1.md) strongly matches the Prop-Maker FeatherWing. Jeremy confirmed USB-C-only power and prior operation of all three colors. Treat D5, D6, D9, A0 and I²C as potentially shared.

The program leaves D5, D6 and D9 unused. A0 through A5 map to GPIO 18, 17, 16, 15, 14 and 8. SDA/SCL use GPIO 3/4 and RX/TX use GPIO 38/39. Physical availability has not been tested. No bus scans were performed.

Jeremy described a standalone high-power LED on a heatsink. The source describes a 3 W RGB LED. The photos match a common-anode star board on a heatsink. Exact component ratings and operating current remain unverified. Software settings alone cannot establish these properties.

Sources include [Adafruit pinout](https://learn.adafruit.com/esp32-s3-reverse-tft-feather/pinouts), [CircuitPython pin aliases](https://github.com/adafruit/circuitpython/blob/8.0.5/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/pins.c), [display](https://github.com/adafruit/circuitpython/blob/8.0.5/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/board.c) and [SPI](https://github.com/adafruit/circuitpython/blob/8.0.5/ports/espressif/boards/adafruit_feather_esp32s3_reverse_tft/mpconfigboard.h).
