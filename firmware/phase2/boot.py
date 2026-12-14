# SPDX-License-Identifier: MIT
"""Keep the external light dark during CircuitPython hardware startup."""
import board
import digitalio

# Disable the supply first. CircuitPython releases these pins after boot.py.
outputs = []
for pin in (board.D10, board.D11, board.D12, board.D13):
    output = digitalio.DigitalInOut(pin)
    output.switch_to_output(value=False)
    outputs.append(output)
