"""Host-only checks with disposable storage, fake time, outputs, radio and MQTT."""
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from unittest import TestCase, main
from unittest.mock import Mock, patch

path = Path(__file__).resolve().parents[1] / "firmware/phase2/code.py"
spec = importlib.util.spec_from_file_location("candidate", path)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
CONFIG = dict(ssid="fixture", password="dummy", aio_username="bench", aio_key="test")


class Radio:
    ipv4_address = None
    available = True

    def connect(self, ssid, password, timeout):
        if not self.available:
            raise OSError("dummy")
        self.ipv4_address = "192.0.2.1"


class Client:
    def __init__(self):
        self.subs = []
        self.messages = []
        self.connected = False
        self.fail = False

    def connect(self):
        self.connected = True

    def disconnect(self):
        self.connected = False

    def is_connected(self):
        return self.connected

    def loop(self, timeout):
        if self.fail:
            raise OSError

    def subscribe(self, topic):
        self.subs.append(topic)

    def publish(self, topic, msg):
        self.messages.append((topic, msg))


class TestPhase2(TestCase):
    def setUp(self):
        self.now = 0
        app.time = NS(monotonic=lambda: self.now)
        self.memory = bytearray(b"\xff"*9 + b"reserved")
        self.store = app.ColorMemory(self.memory)
        self.gate = NS(value=False)
        self.pwm = [NS(duty_cycle=0) for _ in range(3)]
        self.light = app.Light(self.gate, self.pwm, self.store)
        self.radio = Radio()
        self.net = app.Network(self.light, self.radio, CONFIG, lambda _: Client())

    def poll(self, stamp):
        self.now = stamp
        self.net.poll(stamp)

    def test_strict_colors(self):
        self.assertEqual(app.parse_color(b"#Ff007f"), (255, 0, 127))
        self.light.receive("#123ABC")
        for bad in (None, b"\xff", "1234567", "#000", "#112233\n", "#FF+FFF", "#ffffff00", "#fg0000"):
            self.light.receive(bad)
            self.light.tick(self.now+1)
        self.assertEqual(self.light.rgb, (18, 58, 188))
        self.assertTrue(self.gate.value)

    def test_independent_channels(self):
        for value in range(256):
            for rgb in ((value, 255, 0), (value, value, value), (value, 127, 255-value)):
                self.assertEqual(app.duties(rgb), tuple(v << 8 for v in rgb))

    def test_white_and_mixed_color_restore(self):
        for t, color, expected in ((0, "#FFFFFF", (65280, 65280, 65280)),
                                   (5, "#FF8001", (65280, 32768, 256))):
            self.now = t
            self.light.receive(color)
            self.light.tick(self.now+1)
            self.assertEqual(tuple(pin.duty_cycle for pin in self.pwm), expected)
            self.store.poll(t+3)
            pins = [NS(duty_cycle=0) for _ in range(3)]
            app.Light(self.gate, pins, app.ColorMemory(self.memory))
            self.assertEqual(tuple(pin.duty_cycle for pin in pins), expected)

    def test_persistence(self):
        self.light.receive("#ff0000")
        self.now = 2
        self.light.receive("#114477")
        self.store.poll(4)
        self.assertEqual(app.ColorMemory(self.memory).saved, app.BLACK)
        self.store.poll(5)
        self.assertEqual(self.memory[9:], b"reserved")
        saved = app.ColorMemory(self.memory)
        self.assertEqual(saved.saved, (17,68,119))
        light = app.Light(self.gate, self.pwm, saved)
        self.assertEqual(light.output, (4352, 17408, 30464))
        light.receive("#114477")
        self.assertIsNone(saved.pending)
        light.receive("#000000")
        self.assertFalse(self.gate.value)
        self.assertEqual(app.ColorMemory(self.memory).saved, app.BLACK)

    def test_damaged_or_occupied(self):
        self.memory[:9] = app.record((250,10,100))
        self.memory[6] ^= 1
        self.assertEqual(app.ColorMemory(self.memory).saved,app.BLACK)
        for memory in (None,bytearray(2),bytearray(b"other_app"),bytes(9)):
            before = bytes(memory or b"")
            store = app.ColorMemory(memory)
            store.schedule((255,0,1),0)
            store.poll(4)
            self.assertIsNone(store.memory)
            self.assertEqual(bytes(memory or b""),before)

    def test_mqtt_reconnect(self):
        self.poll(0)
        client = self.net.client
        self.assertEqual(client.subs, ["bench/f/feather-brightness", "bench/f/feather-speed", "bench/f/feather-mode", "bench/f/neopixel"])
        client.on_message(client,"bench/f/random","#111111")
        self.assertFalse(self.gate.value)
        client.on_message(client,"bench/f/neopixel","#500200")
        self.poll(10)
        self.assertEqual(client.messages,[("bench/f/feather-brightness/get", "\0"), ("bench/f/feather-speed/get", "\0"), ("bench/f/feather-mode/get", "\0"), ("bench/f/neopixel/get","\0"), ("bench/f/random","10")])
        client.fail = True
        self.poll(11)
        self.assertEqual(self.net.status,"MQTT RETRY")
        self.assertFalse(client.connected)
        self.poll(12)
        self.assertIsNone(self.net.client)
        self.poll(13)
        self.assertEqual(self.net.client.subs,client.subs)
        self.assertEqual(self.light.rgb,(80,2,0))

    def test_picker_request_per_session(self):
        self.light.receive("#112233")
        self.poll(0)
        self.poll(1)
        request = [("bench/f/feather-brightness/get", "\0"), ("bench/f/feather-speed/get", "\0"), ("bench/f/feather-mode/get", "\0"), ("bench/f/neopixel/get", "\0")]
        self.assertEqual(self.net.client.messages, request)
        self.net.message(self.net.client, self.net.topic, "bad")
        self.assertEqual(self.light.rgb, (17,34,51))
        self.net.message(self.net.client, self.net.topic, "#000001")
        self.light.tick(self.now+1)
        self.assertEqual(self.light.output, (0,0,256))
        self.store.poll(5)
        self.assertEqual(app.ColorMemory(self.memory).saved, (0,0,1))
        self.net.client.connected = False
        self.poll(6)
        self.assertEqual(self.net.client.messages, request)
        self.net.message(self.net.client, self.net.topic, "#000000")
        self.assertFalse(self.gate.value)

    def test_offline_then_wifi_loss(self):
        self.radio.available = False
        self.light.receive("#734200")
        for t, delay in ((0,2),(2,4),(6,8),(14,16),(30,32),(62,60),(122,60)):
            self.poll(t)
            self.assertEqual(self.net.retry,t+delay)
            self.assertEqual(self.net.status,"WIFI RETRY")
        self.radio.available = True
        self.poll(182)
        self.assertEqual(self.net.status,"MQTT TLS")
        old = self.net.client
        self.radio.ipv4_address = None
        self.poll(183)
        self.assertFalse(old.connected)
        self.assertEqual(self.net.client.subs,old.subs)
        self.assertEqual(self.light.rgb,(115,66,0))

    def test_slider(self):
        self.poll(0)
        self.light.receive("#ff8001")
        self.light.tick(self.now+1)
        for payload, level in ((b"50",50),("0",0),("1",1),("100.0",100)):
            self.net.message(self.net.client,self.net.level_topic,payload)
            self.assertEqual(self.light.rgb,(255,128,1))
            self.assertEqual(self.light.output,tuple(v*level//100 for v in (65280,32768,256)))
            self.assertEqual(self.gate.value,level>0)
        for bad in (None, "-1", "101", "5.2", "nan", "", " 1", b"\xff"):
            self.assertFalse(self.light.receive(bad,dim=True))
        self.assertEqual(self.light.brightness,100)
        self.light.dimmer.poll(5)
        self.assertEqual(self.memory[9:],b"reserved")

    def test_level_restore(self):
        memory = bytearray(17)
        light = app.Light(self.gate,self.pwm,app.ColorMemory(memory))
        light.receive("25",dim=True)
        light.receive("#4080FF")
        light.storage.poll(4)
        light.dimmer.poll(4)
        reboot = app.Light(self.gate,self.pwm,app.ColorMemory(memory))
        self.assertEqual(reboot.output,(4096,8192,16320))
        reboot.receive("0",dim=True)
        self.assertEqual(app.BrightnessMemory(memory).saved,0)
        self.assertEqual(app.ColorMemory(memory).saved,(64,128,255))

    def test_crossfade(self):
        self.light.receive("#ff0000")
        self.now = app.FADE/2
        self.light.tick(self.now)
        self.assertEqual(self.light.output,(32640,0,0))
        self.light.receive("#0000ff")
        self.assertEqual(self.light.output,(32640,0,0))
        self.light.tick(self.now+1)
        self.assertEqual(self.light.output,(0,0,65280))
        self.light.receive("#000000")
        self.assertFalse(self.gate.value)

    def test_effects(self):
        memory = bytearray(26)
        light = app.Light(self.gate,self.pwm,app.ColorMemory(memory))
        light.receive("#ff8000")
        self.now = 1
        light.receive("50",dim=True)
        light.effect(b"Breathe")
        self.assertEqual(light.output,(32640,16384,0))
        self.now = 4
        light.tick(self.now)
        self.assertLessEqual(light.output[0],1633)
        before = light.output
        light.effect("30",speed=True)
        self.assertEqual(light.output,before)
        light.tick(5)
        self.assertEqual(light.output,(32640,16384,0))
        light.effects.poll(7)
        self.assertEqual(app.EffectMemory(memory).saved,(True,30))
        light.receive("0",dim=True)
        light.tick(10)
        self.assertFalse(self.gate.value)
        self.assertFalse(light.effect("31",speed=True))
        self.assertFalse(light.effect("2",speed=True))
        self.assertFalse(light.effect("invalid"))

    def test_effect_topics(self):
        self.poll(0)
        self.net.message(None,self.net.mode_topic,"Breathe")
        self.net.message(None,self.net.speed_topic,"8")
        self.assertEqual((self.light.mode,self.light.speed),(True,8))
        self.net.message(None,self.net.mode_topic,"Solid")
        self.assertFalse(self.light.mode)
        mem = bytearray(17)+bytearray(b"unrelated")
        store = app.EffectMemory(mem)
        store.schedule((True,10),0)
        store.poll(4)
        self.assertEqual(mem[17:],b"unrelated")

    def test_flames(self):
        for mode, name in ((2,"Candle"),(3,"Fireplace")):
            with patch.object(app.random,"random",side_effect=[0.4,0.7]*500):
                self.light.receive("#0018ff")
                self.light.receive("47",dim=True)
                self.assertTrue(self.light.effect(str(mode)))
                frames = []
                for n in range(150):
                    self.now += 0.02
                    self.light.tick(self.now)
                    r,g,b = self.light.output
                    self.assertTrue(0 < g < r <= 65280*0.47)
                    self.assertEqual(b,0)
                    frames.append(r)
                self.assertGreater(len(set(frames)),4)
                self.assertEqual(self.light.rgb,(0,24,255))
                self.assertTrue(self.light.effect(name))
                self.light.receive("0",dim=True)
                self.assertFalse(self.gate.value)
                self.light.receive("47",dim=True)
                self.light.receive("#000000")
                self.assertFalse(self.gate.value)
                self.light.effect("0")
        self.assertFalse(self.light.effect("6"))

    def test_welding(self):
        light = self.light
        light.receive("#112233")
        light.receive("10",dim=True)
        self.net.message(None,self.net.mode_topic,"5")
        self.assertEqual(light.mode,app.WELDING)
        self.assertTrue(light.effect("Welding"))
        self.assertTrue(app.Controls(light).web("mode","5"))
        frames = []
        for i in range(3000):
            self.now = i / 100
            light.tick(self.now)
            self.assertTrue(all(0 <= v <= 6528 for v in light.output))
            frames.append(light.output)
        self.assertEqual(len(set(frames[:300])),1)
        self.assertIn(app.BLACK,frames)
        self.assertTrue(any(b > g > r and b > 2000 for r,g,b in frames))
        self.assertTrue(any(r > 4000 and b < 20 for r,g,b in frames))
        self.assertTrue(any(200 < r < 1500 and b == 0 for r,g,b in frames))
        light.receive("0",dim=True)
        self.assertFalse(self.gate.value)
        light.receive("10",dim=True)
        light.receive("#000000")
        self.assertFalse(self.gate.value)
        memory = bytearray(26)
        store = app.EffectMemory(memory)
        store.schedule((app.WELDING,10),0)
        store.poll(4)
        self.assertEqual(app.EffectMemory(memory).saved,(5,10))

    def test_aurora(self):
        light = self.light
        light.receive("#0018ff")
        light.receive("9",dim=True)
        self.net.message(None,self.net.mode_topic,"4")
        self.assertEqual(light.mode,app.AURORA)
        self.assertTrue(light.effect(b"Aurora"))
        frames = []
        for n in range(1801):
            self.now = n / 50
            light.tick(self.now)
            self.assertTrue(all(0 <= v <= 65280*0.09 for v in light.output))
            frames.append(light.output)
        self.assertTrue(all(max(abs(x-y) for x,y in zip(a,b)) < 50
                            for a,b in zip(frames,frames[1:])))
        self.assertTrue(any(g > 2*b for r,g,b in frames))
        self.assertTrue(any(r > g and b > r > 1000 for r,g,b in frames))
        self.assertEqual(light.rgb,(0,24,255))
        before = light.output
        light.effect("30",speed=True)
        self.assertEqual(light.output,before)
        self.now += 2
        light.tick(self.now)
        self.assertAlmostEqual(light.animation.position,1)
        light.receive("0",dim=True)
        self.assertFalse(self.gate.value)
        light.receive("9",dim=True)
        light.effect("Solid")
        self.assertEqual(light.output,app.duties((0,24,255),9))
        light.effect("4")
        light.receive("#000000")
        self.assertFalse(self.gate.value)

    def test_aurora_restore(self):
        mem = bytearray(26)
        light = app.Light(self.gate,self.pwm,app.ColorMemory(mem))
        light.receive("#0018ff")
        light.effect("Aurora")
        light.storage.poll(4)
        light.effects.poll(4)
        restored = app.Light(self.gate,self.pwm,app.ColorMemory(mem),startup=True)
        self.assertEqual(restored.mode,app.AURORA)
        self.assertEqual(restored.output,app.BLACK)
        restored.start_gain = 1
        restored.tick(6)
        self.assertTrue(restored.output[1] > restored.output[0] > -1)

    def test_flame_restore(self):
        mem = bytearray(26)
        for mode in range(4):
            store = app.EffectMemory(mem)
            store.schedule((mode,13),0)
            store.poll(4)
            self.assertEqual(app.EffectMemory(mem).saved,(mode,13))
        light = app.Light(self.gate,self.pwm,app.ColorMemory(mem))
        self.assertEqual(light.mode,3)
        self.assertFalse(self.gate.value)
        light.receive("#0000ff")
        self.assertEqual(light.output[2],0)
        self.now = 1
        light.effect("Solid")
        self.assertEqual(light.output,(0,0,65280))

    def test_controls(self):
        c = app.Controls(self.light)
        self.light.receive("43",dim=True)
        c.press(0,False)
        self.assertEqual(self.light.brightness,0)
        c.press(0,False)
        self.assertEqual(self.light.brightness,43)
        c.press(2,False)
        self.assertEqual(self.light.brightness,48)
        c.press(2,True)
        self.assertEqual(self.light.brightness,43)
        c.press(1,True)
        self.assertEqual(self.light.mode,app.WELDING)
        c.press(1,False)
        self.assertEqual(self.light.mode,0)
        c.press(1,False)
        c.press(0,True)
        self.assertEqual(self.light.mode,0)

    def test_button_times(self):
        events = [[],[]]
        def keys(pins,value_when_pressed,pull,interval):
            self.assertTrue(pull)
            self.assertEqual(value_when_pressed,pins==(1,2))
            q = events[int(value_when_pressed)]
            return NS(events=NS(get=lambda:q.pop(0) if q else None))
        c = Mock()
        with patch.object(app,"board",NS(D0=0,D1=1,D2=2),create=True), patch.dict(
                sys.modules,{"keypad":NS(Keys=keys),"supervisor":NS(ticks_ms=lambda:self.now)}):
            b = app.Buttons(c)
        def event(i,t,pressed):
            events[int(i>0)].append(NS(key_number=max(0,i-1),timestamp=t,pressed=pressed))
        event(0,(1<<29)-60,True)
        event(0,40,False)
        event(1,100,True)
        event(1,900,False)
        event(2,1000,True)
        self.now = 1700
        b.poll()
        self.now = 2001
        b.poll()
        event(2,2100,False)
        event(0,2200,True)
        event(0,2220,False)
        b.poll()
        self.assertEqual([x.args for x in c.press.call_args_list],
                         [(0,False),(1,True),(2,True),(2,True)])

    def test_offline_sync(self):
        c = self.net.controls = app.Controls(self.light)
        c.press(1,False)
        c.press(1,False)
        self.poll(1)
        client = self.net.client
        topic = self.net.mode_topic
        self.assertNotIn((topic+"/get","\0"),client.messages)
        self.assertIn((topic,"2"),client.messages)
        self.net.message(client,topic,"1")
        self.assertEqual(self.light.mode,2)
        self.net.message(client,topic,"2")
        self.assertFalse(c.pending)
        self.net.message(client,topic,"3")
        self.assertEqual(self.light.mode,3)
        self.poll(10)
        self.assertNotIn((topic,"3"),client.messages)

    def test_offline_restart(self):
        mem = bytearray(35)
        light = app.Light(self.gate,self.pwm,app.ColorMemory(mem))
        c = app.Controls(light)
        light.receive("32",dim=True)
        c.press(0,False)
        light = app.Light(self.gate,self.pwm,app.ColorMemory(mem))
        c = app.Controls(light)
        self.assertEqual(c.pending,{"level":0})
        c.press(0,False)
        self.assertEqual(light.brightness,32)
        foreign = bytearray(26)+bytearray(b"unrelated")
        self.assertIsNone(app.ButtonMemory(foreign).memory)

    def test_tls_only(self):
        factory = Mock(side_effect=OSError("TLS failed"))
        ctx = object()
        modules = {"wifi":NS(radio=self.radio), "secrets":NS(secrets=CONFIG),
                   "socketpool":NS(SocketPool=lambda _:object()),
                   "ssl":NS(create_default_context=lambda:ctx),
                   "adafruit_minimqtt":NS(),
                   "adafruit_minimqtt.adafruit_minimqtt":NS(MQTT=factory)}
        with patch.dict(sys.modules,modules):
            self.net = app.network_for(self.light)
            self.poll(0)
            self.poll(2)
        self.assertEqual(factory.call_count,2)
        for call in factory.call_args_list:
            kw = call.kwargs
            self.assertEqual((kw["broker"],kw["port"]),("io.adafruit.com",8883))
            self.assertIs(kw["is_ssl"], True)
            self.assertIs(kw["ssl_context"],ctx)
        self.assertEqual(self.net.status,"MQTT RETRY")

    def test_missing_config(self):
        self.net = app.Network(self.light,self.radio,{},None)
        self.poll(0)
        self.assertEqual(self.net.status,"NO CONFIG")
        self.assertIsNone(self.radio.ipv4_address)

    def test_pwm_fault(self):
        self.light.receive("#FF0000")
        self.pwm[1] = object()
        self.light.receive("#00FF00")
        self.light.tick(self.now+1)
        self.assertFalse(self.gate.value)
        self.assertTrue(self.light.fault)
        self.light.receive("#FFFFFF")
        self.assertFalse(self.gate.value)


if __name__ == "__main__":
    main()
