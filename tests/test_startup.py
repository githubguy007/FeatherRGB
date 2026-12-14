"""Simulate the application entry point without loading real hardware or network modules."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
import runpy
import sys

APP = Path(__file__).resolve().parents[1] / "firmware/phase2/code.py"


class EndSimulation(BaseException):
    pass


class Startup(TestCase):
    def test_boot_pins(self):
        writes = []
        def pin(n):
            return NS(switch_to_output=lambda value: writes.append((n,value)))
        with patch.dict(sys.modules, {"board":NS(D10=10,D11=11,D12=12,D13=13),
                                      "digitalio":NS(DigitalInOut=pin)}):
            runpy.run_path(str(APP.with_name("boot.py")))
        self.assertEqual(writes,[(10,False),(11,False),(12,False),(13,False)])

    def test_boot_and_shutdown(self):
        for mode in ("online", "offline", "no_config"):
            with self.subTest(mode=mode):
                self.boot(mode)

    def boot(self, mode):
        group = []
        gate = NS(value=None)
        gate.switch_to_output = lambda value: setattr(gate, "value", value)
        channels = {}
        memory = bytearray(b"FRGB1" + bytes((255,0,0,0xA5 ^ 255)) + bytes(26))

        def pwm(pin, frequency, duty_cycle):
            self.assertIs(gate.value, False)
            self.assertEqual((frequency,duty_cycle),(20000,0))
            channels[pin] = NS(duty_cycle=duty_cycle)
            return channels[pin]

        def restored():
            self.assertTrue(gate.value)
            self.assertEqual([channels[n].duty_cycle for n in (11,12,13)],[65280,0,0])
            self.assertEqual(group[2].text,"99.6%")

        radio = NS(ipv4_address=None)

        def join(*args, **kwargs):
            self.assertFalse(gate.value)
            self.assertEqual([ch.duty_cycle for ch in channels.values()], [0,0,0])
            self.assertEqual(group[0].text,"WiFi OFF  IO OFF *")
            if mode == "offline":
                raise OSError("no route")
            radio.ipv4_address = "192.0.2.2"

        radio.connect = join

        def display(items):
            group.extend(items)

        def bar(pos,size,**kwargs):
            self.assertLessEqual(pos[0]+size[0],240)
            self.assertLessEqual(pos[1]+size[1],135)
            return NS()

        def make_client(**kwargs):
            self.assertTrue(kwargs["is_ssl"])
            self.assertEqual(kwargs["port"],8883)
            return NS(is_connected=lambda:True,connect=lambda:None,subscribe=lambda t:self.assertIn(t,("demo/f/feather-brightness","demo/f/feather-speed","demo/f/feather-mode","demo/f/neopixel")),
                      publish=lambda topic, data:self.assertIn(topic,("demo/f/feather-brightness/get","demo/f/feather-speed/get","demo/f/feather-mode/get","demo/f/neopixel/get")),
                      loop=lambda timeout:None)

        clock = [0.0]
        samples = []

        def stop(seconds):
            clock[0] += seconds
            if seconds == 0.01:
                self.assertFalse(gate.value)
                return
            if seconds == 0.015:
                samples.append(channels[11].duty_cycle)
                self.assertEqual(channels[12].duty_cycle + channels[13].duty_cycle,0)
                return
            self.assertEqual(samples[0],0)
            self.assertEqual(sorted(samples),samples)
            self.assertGreater(len(set(samples)),50)
            restored()
            expected = dict(online="WiFi ON  IO ON", offline="WiFi OFF  IO OFF", no_config="WiFi OFF  IO OFF")
            self.assertEqual(group[0].text,expected[mode]+" *")
            self.assertEqual(group[-1].text,"Solid  100%  Spd 10  #FF0000")
            raise EndSimulation

        config = {} if mode == "no_config" else dict(ssid="fixture",password="dummy",
                                                     aio_username="demo",aio_key="fixture")
        modules = {
            "microcontroller":NS(nvm=memory), "time":NS(monotonic=lambda:clock[0],sleep=stop),
            "keypad":NS(Keys=lambda *a,**kw:NS(events=NS(get=lambda:None))),
            "supervisor":NS(ticks_ms=lambda:0),
            "board":NS(D0=0,D1=1,D2=2,D10=10,D11=11,D12=12,D13=13,DISPLAY=NS(show=display)),
            "digitalio":NS(DigitalInOut=lambda pin:gate), "pwmio":NS(PWMOut=pwm),
            "displayio":NS(Group=list), "terminalio":NS(FONT=None),
            "adafruit_display_text":NS(label=NS(Label=lambda font,**kw:NS(**kw))),
            "adafruit_progressbar":NS(),
            "adafruit_progressbar.horizontalprogressbar":NS(HorizontalProgressBar=bar),
            "wifi":NS(radio=radio), "socketpool":NS(SocketPool=lambda r:object()),
            "ssl":NS(create_default_context=lambda:object()),
            "adafruit_minimqtt":NS(), "adafruit_minimqtt.adafruit_minimqtt":NS(MQTT=make_client),
            "secrets":NS(secrets=config)
        }
        with patch.dict(sys.modules,modules), self.assertRaises(EndSimulation):
            runpy.run_path(str(APP),run_name="__main__")
        self.assertFalse(gate.value)
