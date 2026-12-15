# FeatherRGB Phase 5, adapted from Rainbow Swirl for 3W LED w/ TFT Feather
# SPDX-FileCopyrightText: 2023 Jeremy Behrle for fun
# SPDX-FileCopyrightText: 2021 Hugo Dahl for Adafruit Industries
# SPDX-FileCopyrightText: 2019 & 2022 Kattni Rembor for Adafruit Industries
# SPDX-FileCopyrightText: 2021 Ladyada for Adafruit Industries
# SPDX-License-Identifier: MIT
"""FeatherRGB Phase 5. CircuitPython 8.0.5 and MiniMQTT 7.3.2."""
# Claim the shared power gate before application imports on every reload.
if __name__ == "__main__":
    import board
    import digitalio
    power_gate = digitalio.DigitalInOut(board.D10)
    power_gate.switch_to_output(value=False)

import gc
import math
import random
import time

SAVE_DELAY = 3
MAGIC = b"FRGB1"
RECORD_SIZE = 9
BLACK = (0, 0, 0)


def parse_color(payload):
    if isinstance(payload, (bytes, bytearray)):
        try:
            payload = bytes(payload).decode("utf-8")
        except UnicodeError:
            return None
    if not isinstance(payload, str) or len(payload) != 7 or payload[0] != "#":
        return None
    if any(c not in "0123456789abcdefABCDEF" for c in payload[1:]):
        return None
    return tuple(int(payload[i:i+2], 16) for i in (1, 3, 5))


def duties(rgb, brightness=100):
    """Match the original controller's independent 8-bit to 16-bit scaling."""
    return tuple(value * 256 * brightness // 100 for value in rgb)


def record(rgb):
    return MAGIC + bytes(rgb) + bytes((0xA5 ^ rgb[0] ^ rgb[1] ^ rgb[2],))


def parse_level(payload):
    if isinstance(payload, (bytes, bytearray)):
        try:
            payload = bytes(payload).decode("utf-8")
        except UnicodeError:
            return None
    if not isinstance(payload, str):
        return None
    if payload.endswith(".0"):
        payload = payload[:-2]
    if not 1 <= len(payload) <= 3 or any(c not in "0123456789" for c in payload):
        return None
    level = int(payload)
    return level if level <= 100 else None


class ColorMemory:
    """Use only a blank or owned NVM slot. Leave unrelated bytes alone."""
    start, end = 0, RECORD_SIZE
    marker = MAGIC
    default = off = BLACK

    def encode(self, value):
        return record(value)

    def decode(self, old):
        return tuple(old[5:8])

    def __init__(self, memory):
        self.memory = None
        self.saved = self.default
        self.pending = None
        self.due = 0
        try:
            size = self.end - self.start
            old = bytes(memory[self.start:self.end])
            if len(old) != size:
                return
            if old.startswith(self.marker):
                value = self.decode(old)
                self.saved = value if self.encode(value) == old else self.off
            elif old not in (bytes(size), b"\xff"*size):
                return
            self.memory = memory
        except Exception:
            pass

    def schedule(self, value, now):
        self.pending = value if self.memory is not None and value != self.saved else None
        self.due = now + SAVE_DELAY
        # Don't leave a previous nonzero value queued for the next boot.
        if value == self.off and self.pending is not None:
            self.due = now
            self.poll(now)

    def poll(self, now):
        if self.pending is None or now < self.due:
            return
        try:
            data = self.encode(self.pending)
            self.memory[self.start:self.end] = data
            if bytes(self.memory[self.start:self.end]) != data:
                raise OSError("NVM verification failed")
            self.saved = self.pending
        except Exception:
            self.memory = None
            print("Setting storage unavailable")
        self.pending = None


class BrightnessMemory(ColorMemory):
    start, end = RECORD_SIZE, RECORD_SIZE + 8
    marker = b"FRDIM1"
    default, off = 100, 0

    def encode(self, value):
        return self.marker + bytes((value, value ^ 255))

    def decode(self, old):
        return old[6] if old[6] <= 100 else 0


MODES = ("Solid", "Breathe", "Candle", "Fireplace", "Aurora", "Welding")
SOLID, BREATHE, CANDLE, FIREPLACE, AURORA, WELDING = range(len(MODES))


class EffectMemory(ColorMemory):
    start, end = 17, 26
    marker = b"FEFX1"
    default = (SOLID, 10)
    off = None

    def encode(self, value):
        mode, speed = value
        return self.marker + bytes((mode, speed, mode ^ 255, speed ^ 255))

    def decode(self, old):
        if old[5] < len(MODES) and 3 <= old[6] <= 30:
            return (old[5], old[6])
        return self.default


FADE = 0.65


class Flame:
    """Interpolate irregular targets using elapsed time scaled by the speed knob."""
    def __init__(self, mode):
        self.candle = mode == CANDLE
        self.target = 0.83 if self.candle else 0.42
        self.elapsed = self.duration = 0.0

    def sample(self, dt):
        self.elapsed += dt
        if self.elapsed >= self.duration:
            self.elapsed = 0.0
            self.start = self.target
            r = random.random()
            if self.candle:
                # Mostly steady with short gusts and recoveries.
                self.duration = 0.08 + 0.16 * random.random()
                self.target = 0.72 + 0.28*r if r > 0.09 else 0.42 + 3*r
            else:
                # Longer ember swells with sparse, faster flares.
                self.duration = 0.18 + 0.85 * random.random()
                self.target = 0.18 + 0.65*r*r
                if r > 0.88:
                    self.duration *= 0.4
                    self.target = r
        t = self.elapsed / self.duration
        heat = self.start + (self.target - self.start) * t*t*(3-2*t)
        green = 0.13 + 0.30*heat if self.candle else 0.018 + 0.22*heat*heat
        red = int(65280 * heat)
        return (red, int(red * green), 0)


class Aurora:
    """Drift between cool colors with an independent, slower-changing glow."""
    palette = ((4, 18, 182), (0, 178, 235), (0, 235, 67),
               (0, 123, 182), (90, 8, 238), (34, 6, 161))

    def __init__(self):
        self.position = 0.0
        self.glow = 0.0

    def sample(self, dt):
        # At speed 10 each blend takes six seconds. Keep phases bounded.
        count = len(self.palette)
        self.position = (self.position + dt / 6) % count
        self.glow = (self.glow + dt / 13.7) % 1.0
        i = int(self.position)
        t = self.position - i
        mix = t*t*(3 - 2*t)
        gain = 0.83 + 0.17 * math.sin(2 * math.pi * self.glow)
        start, end = self.palette[i], self.palette[(i + 1) % count]
        return tuple(int(256 * gain * (a + (b-a)*mix)) for a, b in zip(start, end))


class Welding:
    """One repair at a time, with nonblocking, speed-scaled cues."""
    def __init__(self):
        self.cues = self.sequence()
        self.remaining, self.color = next(self.cues)

    def sequence(self):
        rand = random.random
        while True:
            yield 3 + 5*rand(), (1100, 230, 12)
            for _ in range(2):
                yield 0.055 + 0.04*rand(), (24000, 33000, 43000)
                yield 0.13 + 0.27*rand(), BLACK
            yield 0.065, (50000, 54000, 58000)
            arc = 1 + 2*rand()
            while arc > 0:
                length = min(arc, 0.035 + 0.08*rand())
                blue = int(26000 + 26000*rand())
                yield length, (int(blue*(0.20 + 0.38*rand())), int(blue*0.68), blue)
                arc -= length
            for _ in range(2 + int(3*rand())):
                yield 0.04 + 0.04*rand(), (45000, int(8000 + 14000*rand()), 120)
                yield 0.06 + 0.12*rand(), (9000, 560, 0)
            for step in range(60, 0, -1):
                heat = step / 60
                yield 0.03, (int(17000*heat*heat), int(2600*heat**4), 0)
            yield 0.5 + 1.5*rand() + (8 if rand() < 0.15 else 0), BLACK

    def sample(self, dt):
        # Skip missed cues after network stalls without replaying a burst.
        self.remaining -= min(dt, 3.0)
        while self.remaining <= 0:
            duration, self.color = next(self.cues)
            self.remaining += duration
        return self.color


def animation(mode):
    if mode == WELDING:
        return Welding()
    if mode == AURORA:
        return Aurora()
    if mode in (CANDLE, FIREPLACE):
        return Flame(mode)
    return None


class Light:
    def __init__(self, gate, channels, storage, startup=False):
        self.start_gain = 0 if startup else 1
        self.fault = False
        self.gate = gate
        self.channels = channels
        self.storage = storage
        self.dimmer = BrightnessMemory(storage.memory)
        self.brightness = self.dimmer.saved
        self.effects = EffectMemory(storage.memory)
        self.mode, self.speed = self.effects.saved
        self.animation = animation(self.mode)
        self.phase = 0.0
        self.last_tick = time.monotonic()
        self.fade_start = None
        self.rgb = storage.saved
        self.base = duties(self.rgb)
        self.output = BLACK
        try:
            self.tick(self.last_tick)
        except Exception:
            self.gate.value = False
            raise

    def write(self, output):
        if output == self.output:
            return
        # Dim outgoing channels before brightening incoming ones.
        for i in range(3):
            if output[i] < self.output[i]:
                self.channels[i].duty_cycle = output[i]
        for i in range(3):
            if output[i] > self.output[i]:
                self.channels[i].duty_cycle = output[i]
        self.gate.value = any(output)
        self.output = output

    def receive(self, payload, dim=False):
        if self.fault:
            return False
        value = parse_level(payload) if dim else parse_color(payload)
        if value is None:
            print("Ignored invalid setting")
            return False
        if value == (self.brightness if dim else self.rgb):
            return True
        now = time.monotonic()
        if dim:
            self.brightness = value
        else:
            self.rgb = value
            self.origin = self.base
            self.fade_start = now if value != BLACK and self.brightness else None
        if not self.tick(now):
            return False
        store = self.dimmer if dim else self.storage
        store.schedule(value, now)
        return True

    def effect(self, payload, speed=False):
        if self.fault:
            return False
        if speed:
            value = parse_level(payload)
            if value is None or not 3 <= value <= 30:
                return False
        else:
            if isinstance(payload, (bytes, bytearray)):
                try:
                    payload = bytes(payload).decode("utf-8")
                except UnicodeError:
                    return False
            if not isinstance(payload, str):
                return False
            name = payload.lower()
            value = parse_level(name)
            if value is None:
                value = {"solid": SOLID, "off": SOLID, "on": BREATHE, "breathe": BREATHE,
                         "candle": CANDLE, "fireplace": FIREPLACE, "aurora": AURORA,
                         "welding": WELDING}.get(name)
            if value is None or value >= len(MODES):
                return False
        if value == (self.speed if speed else self.mode):
            return True
        now = time.monotonic()
        if not self.tick(now):
            return False
        if speed:
            self.speed = value
        else:
            self.mode = value
            self.animation = animation(value)
            self.phase = 0.0
        self.effects.schedule((self.mode, self.speed), now)
        return self.tick(now)

    def tick(self, now):
        if self.fault:
            return False
        if self.fade_start is not None:
            t = min(1.0, max(0.0, (now - self.fade_start) / FADE))
            if t >= 1 or not self.brightness:
                self.fade_start = None
            else:
                mix = t*t*(3 - 2*t)
                self.base = tuple(round(a + (b-a)*mix)
                                  for a, b in zip(self.origin, duties(self.rgb)))
        if self.fade_start is None:
            self.base = duties(self.rgb)
        level = self.brightness * self.start_gain
        elapsed = max(0, now - self.last_tick)
        base = self.base
        if self.animation is not None:
            base = self.animation.sample(elapsed * self.speed / 10) if self.rgb != BLACK else BLACK
        elif self.mode == BREATHE:
            self.phase = (self.phase + elapsed * self.speed / 60) % 1.0
            level *= 0.525 + 0.475 * math.cos(2 * math.pi * self.phase)
        self.last_tick = now
        try:
            self.write(tuple(int(v * level / 100) for v in base))
        except Exception:
            self.gate.value = False
            self.fault = True
            self.output = BLACK
            self.storage.schedule(BLACK, time.monotonic())
            print("PWM fault, output disabled")
            return False
        return True


class ButtonMemory(ColorMemory):
    # Retain the last nonzero level and unsent controls across offline restarts.
    start, end = 26, 35
    marker = b"FKEY1"
    default = (10, 255, 255)
    off = None

    def encode(self, value):
        resume, level, mode = value
        return self.marker + bytes((resume, level, mode, resume ^ level ^ mode ^ 165))

    def decode(self, old):
        resume, level, mode = old[5:8]
        if (1 <= resume <= 100 and (level <= 100 or level == 255)
                and (mode < len(MODES) or mode == 255)):
            return (resume, level, mode)
        return self.default


class Controls:
    def __init__(self, light):
        self.light = light
        self.store = ButtonMemory(light.storage.memory)
        self.resume, level, mode = self.store.saved
        self.pending = {}
        self.next_send = 0
        self.retry = {}
        if level != 255:
            self.change("level", level)
        if mode != 255:
            self.change("mode", mode)
        self.remember()

    def remember(self):
        if self.light.brightness:
            self.resume = self.light.brightness
        value = (self.resume, self.pending.get("level", 255), self.pending.get("mode", 255))
        if value != self.store.pending:
            now = time.monotonic()
            self.store.schedule(value, now)
            if value[1] == 0:
                self.store.due = now
                self.store.poll(now)

    def change(self, field, value):
        light = self.light
        if field == "mode":
            ok = light.effect(str(value))
        else:
            if light.brightness:
                self.resume = light.brightness
            ok = light.receive(str(value), dim=True)
        if ok:
            self.pending[field] = value
            self.retry[field] = time.monotonic() + 0.35
            self.remember()

    def press(self, button, held):
        light = self.light
        level = light.brightness
        if button == 0 and not held:
            self.change("level", 0 if level else self.resume)
        elif button == 2:
            target = max(0, min(100, level + (-5 if held else 5)))
            if target != level:
                self.change("level", target)
        else:
            target = SOLID if button == 0 else (light.mode + (-1 if held else 1)) % len(MODES)
            if target != light.mode:
                self.change("mode", target)
        print("FeatherRGB button", button, "hold" if held else "tap",
              MODES[light.mode], light.brightness)

    def web(self, field, val):
        if self.light.fault:
            return False
        if field == "color":
            rgb = parse_color(val)
            if rgb is None or not self.light.receive(val):
                return False
            self.pending[field] = "#%02X%02X%02X" % rgb
        else:
            value = parse_level(val)
            if value is None:
                return False
            if field == "speed":
                if not self.light.effect(val, speed=True):
                    return False
                self.pending[field] = value
            elif field == "level" or (field == "mode" and value < len(MODES)):
                self.change(field, value)
                return not self.light.fault
            else:
                return False
        self.retry[field] = time.monotonic() + 0.35
        return True

    def accept(self, field, payload):
        # Ignore older echoes until the broker returns the newest local value.
        if field not in self.pending:
            return True
        if field == "color":
            matches = parse_color(payload) == parse_color(self.pending[field])
        else:
            matches = parse_level(payload) == self.pending[field]
        if matches:
            del self.pending[field]
            self.remember()
        return False

    def flush(self, network, now):
        if now < self.next_send:
            return
        for field, topic in network.fields.items():
            if field in self.pending and now >= self.retry[field]:
                self.retry[field] = now + 8
                self.next_send = now + 3
                network.client.publish(topic, str(self.pending[field]))
                return


class Buttons:
    def __init__(self, controls):
        import keypad
        import supervisor
        self.clock = supervisor.ticks_ms
        self.controls = controls
        self.keys = (keypad.Keys((board.D0,), value_when_pressed=False, pull=True, interval=0.025),
                     keypad.Keys((board.D1, board.D2), value_when_pressed=True, pull=True, interval=0.025))
        self.chord = False
        self.down = [None]*3
        self.fired = [False]*3

    def poll(self):
        for offset, keys in enumerate(self.keys):
            event = keys.events.get()
            while event is not None:
                i = offset + event.key_number
                if event.pressed:
                    self.down[i] = event.timestamp
                    self.fired[i] = False
                    if i and self.down[3-i] is not None and not self.fired[3-i]:
                        self.chord = True
                        self.fired[1] = self.fired[2] = True
                        self.chord_start = event.timestamp
                elif self.down[i] is not None:
                    duration = (event.timestamp - self.down[i]) % (1 << 29)
                    if not self.fired[i] and duration >= 35:
                        self.controls.press(i, duration >= 700)
                    self.down[i] = None
                    if i and self.chord:
                        self.chord = False
                        self.down[3-i] = None
                event = keys.events.get()
        now = self.clock()
        toggle = False
        if self.chord and (now - self.chord_start) % (1 << 29) >= 1500:
            toggle = True
            self.chord = False
            self.down[1] = self.down[2] = None
        for i, start in enumerate(self.down):
            if i and self.chord:
                continue
            if start is None:
                continue
            elapsed = (now - start) % (1 << 29)
            if elapsed >= 700 and not self.fired[i]:
                self.controls.press(i, True)
                self.fired[i] = True
                self.down[i] = now
            elif i == 2 and self.fired[i] and elapsed >= 300:
                self.controls.press(i, True)
                self.down[i] = now
        return toggle


class Network:
    def __init__(self, light, radio, config, factory):
        self.light = light
        self.controls = None
        self.radio = radio
        self.config = config
        self.factory = factory
        self.client = None
        self.retry = 0
        self.delay = 2
        self.beat = 0
        self.received = set()
        self.status = "OFFLINE"
        self.ready = all(config.get(k) for k in ("ssid", "password", "aio_username", "aio_key"))
        if self.ready:
            prefix = config["aio_username"] + "/f/"
            self.level_topic = prefix + "feather-brightness"
            self.topic = prefix + "neopixel"
            self.mode_topic = prefix + "feather-mode"
            self.speed_topic = prefix + "feather-speed"
            self.topics = (self.level_topic, self.speed_topic, self.mode_topic, self.topic)
            self.fields = {"level": self.level_topic, "mode": self.mode_topic,
                           "speed": self.speed_topic, "color": self.topic}
            self.heartbeat = prefix + "random"
        else:
            self.status = "NO CONFIG"

    def message(self, client, topic, payload):
        if topic in self.topics:
            self.received.add(topic)
        if self.controls:
            for field, target in self.fields.items():
                if topic == target and not self.controls.accept(field, payload):
                    return
        if topic == self.level_topic and self.light.receive(payload, dim=True):
            if self.controls:
                self.controls.remember()
            print("FeatherRGB brightness", self.light.brightness, "PWM", self.light.output)
        elif topic == self.topic and self.light.receive(payload):
            print("FeatherRGB picker #%02X%02X%02X" % self.light.rgb)

        elif topic in (self.mode_topic, self.speed_topic):
            if self.light.effect(payload, speed=topic == self.speed_topic):
                print("FeatherRGB mode", MODES[self.light.mode],
                      "speed", self.light.speed)

    def drop(self):
        client, self.client = self.client, None
        if client is not None:
            try:
                client.disconnect()
            except Exception:
                # MiniMQTT 7.3.2 may fail before closing a stale socket.
                try:
                    client._sock.close()
                except Exception:
                    pass
        gc.collect()

    def poll(self, now):
        if not self.ready or now < self.retry:
            return
        stage = "WIFI"
        try:
            if self.radio.ipv4_address is None:
                self.drop()
                self.radio.connect(self.config["ssid"], self.config["password"], timeout=5)
                if self.radio.ipv4_address is None:
                    raise OSError("No link")
            stage = "MQTT"
            if self.client is None or not self.client.is_connected():
                self.drop()
                self.client = self.factory(self.config)
                self.client.on_message = self.message
                self.received.clear()
                self.client.connect()
                for topic in self.topics:
                    self.client.subscribe(topic)
                print("FeatherRGB MQTT TLS subscribed")
                for topic in self.topics:
                    if self.controls and any(self.fields[f] == topic for f in self.controls.pending):
                        self.received.add(topic)
                        continue
                    self.client.publish(topic + "/get", "\0")
                self.beat = time.monotonic() + 10
            self.client.loop(timeout=0.01)
            stamp = time.monotonic()
            if self.controls:
                self.controls.flush(self, stamp)
            if stamp >= self.beat:
                self.client.publish(self.heartbeat, str(int(stamp)))
                self.beat = stamp + 10
            self.status = "MQTT TLS"
            self.delay = 2
        except Exception as exc:
            self.drop()
            self.status = stage + " RETRY"
            print(self.status, type(exc).__name__, self.delay)
            self.retry = time.monotonic() + self.delay
            self.delay = min(60, self.delay * 2)


def network_for(light):
    import wifi
    import socketpool
    import ssl
    from adafruit_minimqtt.adafruit_minimqtt import MQTT
    from secrets import secrets
    pool = socketpool.SocketPool(wifi.radio)

    def factory(config):
        return MQTT(broker="io.adafruit.com", port=8883, is_ssl=True,
                    ssl_context=ssl.create_default_context(), socket_pool=pool,
                    username=config["aio_username"], password=config["aio_key"],
                    connect_retries=1, socket_timeout=2, recv_timeout=6)
    network = Network(light, wifi.radio, secrets, factory)
    network.pool = pool
    return network


class Screen:
    def __init__(self, display):
        import displayio
        import terminalio
        from adafruit_display_text import label
        from adafruit_progressbar.horizontalprogressbar import HorizontalProgressBar
        group = displayio.Group()
        self.header = label.Label(terminalio.FONT, text="OFFLINE", color=0xFFD064, x=8, y=9)
        group.append(self.header)
        self.rows = []
        for i, color in enumerate((0xFF4545, 0x40E580, 0x4396FF)):
            y = 44 + i*30
            bar = HorizontalProgressBar((8, y), (160, 20), bar_color=color,
                                        outline_color=color, fill_color=0)
            text = label.Label(terminalio.FONT, text="0.0%", color=color, x=180, y=y+10)
            group.append(bar)
            group.append(text)
            self.rows.append((bar, text))
        self.summary = label.Label(terminalio.FONT, text="", color=0xFFFFFF, x=8, y=28)
        group.append(self.summary)
        self.display = display
        self.dashboard = group
        self.pairing = None
        display.show(group)
        self.last = None

    def show_pairing(self, address, pin):
        import displayio
        import terminalio
        from adafruit_display_text import label
        page = displayio.Group()
        width = self.display.width
        cell = terminalio.FONT.get_bounding_box()[0]
        scale = min(3, (width - 12) // (len(address) * cell))
        for text, size, y, color in (
                (address, scale, 23, 0xFFFFFF),
                ("PORT 8080", 2, 58, 0x77CFFF),
                ("PIN", 2, 102, 0xFFD064),
                (pin, 4, 102, 0xFFD064)):
            x = (width-len(text)*size*cell)//2
            if y == 102:
                left = (width - (3*2 + 6*4)*cell - 12)//2
                x = left if text == "PIN" else left + 6*cell + 12
            page.append(label.Label(terminalio.FONT, text=text, scale=size,
                                    color=color, x=x, y=y))
        self.display.show(page)
        self.pairing = (address, pin)

    def update(self, light, status, controls=None, wifi=False, note=""):
        if isinstance(note, tuple):
            if not light.fault:
                if self.pairing != note:
                    self.show_pairing(*note)
                return
            note = ""
        if self.pairing is not None:
            self.display.show(self.dashboard)
            self.pairing = None
            self.last = None
        if light.fault:
            status = "PWM FAULT"
        stores = (light.storage, light.dimmer, light.effects)
        if controls:
            stores += (controls.store,)
        flag = " RAM" if any(s.memory is None for s in stores) else (
            " *" if any(s.pending is not None for s in stores) else "")
        mode = MODES[light.mode]
        sync = " SYNC" if controls and controls.pending else ""
        if note == "Phone connected":
            sync += " PHONE"
            note = ""
        state = (status, light.rgb, light.brightness, mode, light.speed, wifi, flag, sync, note)
        if self.last != state:
            self.last = state
            if light.fault:
                self.header.text = "PWM FAULT"
            else:
                self.header.text = "WiFi %s  IO %s%s%s" % (
                    "ON" if wifi else "OFF", "ON" if status == "MQTT TLS" else "OFF", sync, flag)
            self.summary.text = note or "%s  %d%%  Spd %d  #%02X%02X%02X" % (
                (mode, light.brightness, light.speed) + light.rgb)
            self.header.color = 0x40E580 if status == "MQTT TLS" else 0xFFD064
        elif self.last_output == light.output or time.monotonic() < self.next_frame:
            return
        self.last_output = light.output
        self.next_frame = time.monotonic() + 0.12
        for (bar, text), duty in zip(self.rows, light.output):
            tenths = (duty*1000 + 32767)//65535
            bar.value = (tenths+5)//10
            text.text = "%d.%d%%" % (tenths//10, tenths%10)


def start_light(light, network):
    # Keep output inhibited while individual MQTT restore messages arrive.
    if network is not None and network.ready:
        network.poll(time.monotonic())
        deadline = time.monotonic() + 1.5
        while (network.client is not None and len(network.received) < len(network.topics)
               and time.monotonic() < deadline):
            network.poll(time.monotonic())
            time.sleep(0.01)
    print("FeatherRGB startup PWM", light.output)
    # Ramp independently of the picker fade. Never persist intermediate frames.
    start = time.monotonic()
    while not light.fault:
        now = time.monotonic()
        t = min(1.0, (now - start) / 1.0)
        light.start_gain = t*t*(3 - 2*t)
        light.tick(now)
        if t >= 1:
            print("FeatherRGB ramp complete PWM", light.output)
            return
        time.sleep(0.015)


def run(gate):
    import microcontroller
    import pwmio
    try:
        channels = [pwmio.PWMOut(pin, frequency=20000, duty_cycle=0)
                    for pin in (board.D11, board.D12, board.D13)]
        screen = Screen(board.DISPLAY)
        storage = ColorMemory(getattr(microcontroller, "nvm", None))
        light = Light(gate, channels, storage, startup=True)
        controls = Controls(light)
        buttons = Buttons(controls)
        print("FeatherRGB buttons ready")
        screen.update(light, "OFFLINE", controls)
        print("FeatherRGB local ready #%02X%02X%02X" % light.rgb, "brightness", light.brightness,
              "mode", MODES[light.mode], light.speed)
        try:
            network = network_for(light)
            network.controls = controls
        except Exception as exc:
            network = None
            print("Local mode", type(exc).__name__)
        phone = None
        note = ""
        start_light(light, network)
        while True:
            toggle = buttons.poll()
            controls.store.poll(time.monotonic())
            storage.poll(time.monotonic())
            light.dimmer.poll(time.monotonic())
            light.effects.poll(time.monotonic())
            if network is not None:
                network.poll(time.monotonic())
            if light.mode or light.fade_start is not None:
                light.tick(time.monotonic())
            if toggle or phone is not None:
                try:
                    if network is None:
                        note = "Phone needs WiFi"
                    else:
                        if phone is None:
                            from phone import Phone
                            phone = Phone(network.pool, controls)
                        phone.poll(network.radio.ipv4_address, toggle)
                        note = phone.note
                        if not phone.listener:
                            phone = None
                except Exception as exc:
                    print("FeatherRGB phone unavailable", type(exc).__name__)
                    if phone:
                        phone.close()
                    phone = None
                    note = "Phone unavailable"
            screen.update(light, network.status if network else "LOCAL ONLY", controls,
                          network is not None and network.radio.ipv4_address is not None, note)
            time.sleep(0.005 if light.mode or light.fade_start is not None else 0.05)
    finally:
        gate.value = False


if __name__ == "__main__":
    run(power_gate)
