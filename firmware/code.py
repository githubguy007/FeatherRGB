# Rainbow Swirl for 3W LED w/ TFT Feather
# SPDX-FileCopyrightText: 2023 Jeremy Behrle for fun
# SPDX-FileCopyrightText: 2021 Hugo Dahl for Adafruit Industries
# SPDX-FileCopyrightText: 2019 & 2022 Kattni Rembor for Adafruit Industries
# SPDX-FileCopyrightText: 2021 Ladyada for Adafruit Industries
# SPDX-License-Identifier: MIT

import time
import ssl
from random import randint
import board
import microcontroller
import socketpool
import wifi
import displayio
import pwmio
import digitalio
#import neopixel
import terminalio
#from rainbowio import colorwheel
from adafruit_progressbar.horizontalprogressbar import HorizontalProgressBar
from adafruit_display_text import label
import adafruit_minimqtt.adafruit_minimqtt as MQTT
from adafruit_io.adafruit_io import IO_MQTT

try:
    from secrets import secrets
except ImportError:
    print("WiFi and Adafruit IO credentials are kept in secrets.py - please add them there!")
    raise

# Add your Adafruit IO Username and Key to secrets.py
# (visit io.adafruit.com if you need to create an account,
# or if you need to obtain your Adafruit IO key.)
aio_username = secrets["aio_username"]
aio_key = secrets["aio_key"]

# WiFi
try:
    print("Connecting to %s" % secrets["ssid"])
    wifi.radio.connect(secrets["ssid"], secrets["password"])
    print("Connected to %s!" % secrets["ssid"])
# Wi-Fi connectivity fails with error messages, not specific errors, so this except is broad.
except Exception as e:  # pylint: disable=broad-except
    print("Failed to connect to WiFi. Error:", e, "\nBoard will hard reset in 30 seconds.")
    time.sleep(30)
    microcontroller.reset()

# Initialise NeoPixel
#pixel = neopixel.NeoPixel(board.NEOPIXEL, 1, brightness=0.3)

# Define callback functions which will be called when certain events happen.
def connected(client):
    print("Connected to Adafruit IO!  Listening for NeoPixel changes...")
    # Subscribe to Adafruit IO feed called "neopixel"
    client.subscribe("neopixel")


def message(client, feed_id, payload):  # pylint: disable=unused-argument
    print("Feed {0} received new value: {1}".format(feed_id, payload))
    if feed_id == "neopixel":
        print("Feed ID: {}".format(feed_id))
        print("Payload: {}".format(payload[1:],16))
        ColorPicker = (int(payload[1:], 16))
        print("ColorPicker: {}".format(ColorPicker))
        r = (ColorPicker >> 16) & 0xFF
        print("R: {}".format(r))
        g = (ColorPicker >> 8) & 0xFF
        print("G: {}".format(g))
        b = ColorPicker & 0xFF
        print("B: {}".format(b))
        red.duty_cycle = int(r * 65536 / 256)
        red_progress_bar.value = int((r+correct_range)/256*100)
        red_progress_label.text = (str(int((r+correct_range-1)/256*100)) + "%")
        green.duty_cycle = int(g * 65536 / 256)
        green_progress_bar.value = int((g+correct_range)/256*100)
        green_progress_label.text = (str(int((g+correct_range-1)/256*100)) + "%")
        blue.duty_cycle = int(b * 65536 / 256)
        blue_progress_bar.value = int((b+correct_range)/256*100)
        blue_progress_label.text = (str(int((b+correct_range-1)/256*100)) + "%")

# Create a socket pool
pool = socketpool.SocketPool(wifi.radio)

# Initialize a new MQTT Client object
mqtt_client = MQTT.MQTT(
    broker="io.adafruit.com",
    username=secrets["aio_username"],
    password=secrets["aio_key"],
    socket_pool=pool,
    ssl_context=ssl.create_default_context(),
)

# Initialize Adafruit IO MQTT "helper"
io = IO_MQTT(mqtt_client)

# Set up the callback methods above
io.on_connect = connected
io.on_message = message

timestamp = 0

# Make the display context
splash = displayio.Group()
board.DISPLAY.show(splash)

# set horizontal progress bar width and height relative to board's display
h_width = board.DISPLAY.width - 40
h_height = 30

red_h_x = 20
red_h_y = 10

green_h_x = 20
green_h_y = 50

blue_h_x = 20
blue_h_y = 90

# range end is exclusive so we need correct for range end being 101
correct_range = 3

# Create a new progress_bar objects at their x, y locations
red_progress_bar = HorizontalProgressBar(
    (red_h_x, red_h_y),
    (h_width, h_height),
    bar_color=0xFF0000,
    outline_color=0xFFAAAA,
    fill_color=0x000000,
    )

green_progress_bar = HorizontalProgressBar(
    (green_h_x, green_h_y),
    (h_width, h_height),
    bar_color=0x009900,
    outline_color=0xAAFFAA,
    fill_color=0x000000,
    )

blue_progress_bar = HorizontalProgressBar(
    (blue_h_x, blue_h_y),
    (h_width, h_height),
    bar_color=0x0000FF,
    outline_color=0xAAAAFF,
    fill_color=0x000000,
    )

# Create Display Text Objects to Show Percent of Progress
red_progress_text_group = displayio.Group(scale=2, x=110, y=red_h_y+15)
red_progress_text = "0%"
red_progress_label = label.Label(terminalio.FONT, text=red_progress_text, color=0xFFAAAA)
red_progress_text_group.append(red_progress_label)

green_progress_text_group = displayio.Group(scale=2, x=110, y=green_h_y+15)
green_progress_text = "0%"
green_progress_label = label.Label(terminalio.FONT, text=green_progress_text, color=0xAAFFAA)
green_progress_text_group.append(green_progress_label)

blue_progress_text_group = displayio.Group(scale=2, x=110, y=blue_h_y+15)
blue_progress_text = "0%"
blue_progress_label = label.Label(terminalio.FONT, text=blue_progress_text, color=0xAAAAFF)
blue_progress_text_group.append(blue_progress_label)

# Append progress_bars & text to the splash group display
splash.append(red_progress_bar)
splash.append(red_progress_text_group)
splash.append(green_progress_bar)
splash.append(green_progress_text_group)
splash.append(blue_progress_bar)
splash.append(blue_progress_text_group)

# For the 3W LED

#sleep_time = 0.1 # To slow down down the LED color changes

enable = digitalio.DigitalInOut(board.D10)
enable.direction = digitalio.Direction.OUTPUT
enable.value = True

red = pwmio.PWMOut(board.D11, duty_cycle=0, frequency=20000)
green = pwmio.PWMOut(board.D12, duty_cycle=0, frequency=20000)
blue = pwmio.PWMOut(board.D13, duty_cycle=0, frequency=20000)

while True:
    try:
        # If Adafruit IO is not connected...
        if not io.is_connected:
            # Connect the client to the MQTT broker.
            print("Connecting to Adafruit IO...")
            io.connect()
        # Explicitly pump the message loop.
        io.loop()
        # Obtain the "random" value, print it and publish it to Adafruit IO every 10 seconds.
        if (time.monotonic() - timestamp) >= 10:
            #random_number = "{}".format(randint(0, 255))
            #print("Current 'random' number: {}".format(random_number))
            #io.publish("random", random_number)
            print("Last timestamp: {}".format(timestamp))
            io.publish("random", timestamp)
            timestamp = time.monotonic()
    # Adafruit IO fails with internal error types and WiFi fails with specific messages.
    # This except is broad to handle any possible failure.
    except Exception as e:  # pylint: disable=broad-except
        print("Failed to get or send data, or connect. Error:", e,
              "\nBoard will hard reset in 30 seconds.")
        time.sleep(30)
        microcontroller.reset()

