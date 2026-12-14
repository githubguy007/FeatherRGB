# Phase 1 · RGB driver identification

December 13, 2026 · USB-only supply and prior RGB operation confirmed by owner

## Evidence from the installed program

The 118 accessible files match the Phase 0 snapshot. All five offline tests passed. The [source](../firmware/code.py) sets D10 high and initializes D11, D12 and D13 for red, green and blue at 20 kHz and zero duty. A feed message can change those outputs without local interaction. The code does not identify the external circuit or measure current.

## Candidate hardware

The [Adafruit Prop-Maker FeatherWing, PID 3988](https://www.adafruit.com/product/3988) is a strong match. Its [3 Watt LED example](https://learn.adafruit.com/adafruit-prop-maker-featherwing/circuitpython) uses the same four pins, channel order, frequency and initialization. The matching example identifies a likely design source. It cannot establish that this particular unit uses the Wing.

The following table describes [Adafruit’s reference schematic](https://github.com/adafruit/Adafruit-Prop-Maker-FeatherWing-PCB/blob/master/Adafruit%20Prop%20Maker%20FeatherWing.sch). Connector numbering is schematic numbering. Verify orientation and revision on the installed board.

| Firmware signal | Reference circuit | JP5 |
| --- | --- | --- |
| D10 high | Q2 and Q3 switch the shared V+ rail from diode-isolated USB or battery power | 1, common positive |
| D11 red | Q6 and R7, 3 Ω | 2 |
| D12 green | Q5 and R8, 1.75 Ω | 3 |
| D13 blue | Q4 and R9, 1.75 Ω | 4 |

This design uses low-side MOSFET switches and series resistors. Channel current depends on the supply, circuit drops and the LED. PWM duty alone does not determine the current during each pulse. D10 also controls power to other Wing functions. If this board is fitted, reserve D5 for external NeoPixel data, D6 for accelerometer interrupt, D9 for the external switch and A0 for audio. The accelerometer shares I²C.

[Adafruit’s common-anode 3 W RGB LED, PID 2530](https://www.adafruit.com/product/2530) is one possible emitter. Its published specifications apply only to that part. A heatsink or a “3 W” comment does not establish the model, current rating or cooling capacity.

## Photo review

The hardware review used three private photos. The front shows the ESP32-S3 Reverse TFT with three zero readings. Those are software indications only. The rear board matches the [Prop-Maker layout](https://cdn-shop.adafruit.com/970x728/3988-00.jpg), including the three-pin NeoPixel socket, four RGB leads, three resistors and switches, volume trim and speaker socket. Exact revision and resistor markings are unresolved. The emitter is on a star board mounted on a black heatsink.

### Owner confirmation

Jeremy confirmed that this exact assembly previously operated correctly on all three colors and is powered exclusively through USB-C. No battery or separate supply is used. Preserve the wiring as found. The working history makes a common-positive and red-channel swap unlikely. Current operation has not been tested in this phase.

### Interpreting the photographs

With the Wing component side facing the camera, USB down and the three-pin socket up, the [PCB layout](https://github.com/adafruit/Adafruit-Prop-Maker-FeatherWing-PCB/blob/master/Adafruit%20Prop%20Maker%20FeatherWing.brd) puts JP5 in +, R, G, B order from left to right. The four visible wire loops appear white, red, green, blue. The solder connections and routing through the strain-relief holes are obscured.

On the emitter, blue and green line up with B and G. Orienting [Adafruit’s LED pad photo](https://cdn-shop.adafruit.com/970x728/2530-05.jpg) the same way puts red at common positive and white at red negative. This suggests a possible swap, not proof of one. Do not change wiring from wire color or photo position alone.

The photographs alone do not establish continuity. If a fault arises, disconnect all power before checking the actual solder pads. Expected paths are + to +, R to R−, G to G− and B to B−. No rewiring is indicated by current evidence.

### Remaining electrical limits

The USB source current budget, actual channel currents, installed resistance values, exact LED rating and thermal performance remain unmeasured. Prior operation does not establish a continuous full-white operating limit. The original program can accept remote commands while powered.

No GPIO test, device write or MQTT message was used for this review.
