"""Phone protocol and controls using local fixtures only."""
import importlib.util
from unittest import TestCase
from unittest.mock import Mock, patch
from types import SimpleNamespace as NS
from test_phase2 import app, path, CONFIG, Radio, Client

spec = importlib.util.spec_from_file_location("phone", path.with_name("phone.py"))
phone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(phone)


class PhoneTest(TestCase):
    def setUp(self):
        self.light = app.Light(NS(value=False), [NS(duty_cycle=0) for _ in range(3)],
                               app.ColorMemory(bytearray(35)))
        self.controls = app.Controls(self.light)
        self.server = phone.Phone(Mock(), self.controls)
        self.server.toggle("test.local")
        self.header = "POST /control HTTP/1.1\r\nHost: test.local:8080\r\nX-Feather: "+self.server.pin

    def test_auth(self):
        self.assertEqual(self.server.handle(self.header[:-2], "power")[0],403)
        self.assertEqual(self.server.handle(self.header+"\r\nOrigin: http://foreign", "power")[0],403)
        self.assertEqual(self.server.handle(self.header.replace("test.local","foreign"),"power")[0],403)
        self.assertEqual(self.server.handle(self.header,"state"),(200,b'[100,0,10,"#000000"]'))
        self.assertEqual(self.server.handle("GET / HTTP/1.1\r\nHost: test.local:8080","")[1],phone.PAGE)
        self.server.expires = 0
        self.server.poll("test.local")
        self.assertIsNone(self.server.listener)

    def test_pairing_display(self):
        import sys
        display = NS(width=240,show=Mock())
        modules = {"displayio":NS(Group=list),
                   "terminalio":NS(FONT=NS(get_bounding_box=lambda:(6,12))),
                   "adafruit_display_text":NS(label=NS(Label=lambda *a, **kw:NS(**kw))),
                   "adafruit_progressbar":NS(),
                   "adafruit_progressbar.horizontalprogressbar":NS(HorizontalProgressBar=lambda *a,**kw:NS())}
        with patch.dict(sys.modules, modules):
            screen = app.Screen(display)
            for address, size in (("0.0.0.0",3),("255.255.255.255",2)):
                note = (address,"001234")
                screen.update(self.light,"MQTT TLS",note=note)
                page = display.show.call_args.args[0]
                self.assertEqual([row.text for row in page],[address,"PORT 8080","PIN","001234"])
                self.assertEqual([row.scale for row in page],[size,2,2,4])
                for row in page:
                    self.assertGreaterEqual(row.x,0)
                    self.assertLessEqual(row.x+len(row.text)*6*row.scale,240)
                    self.assertGreaterEqual(row.y-6*row.scale,0)
                    self.assertLessEqual(row.y+6*row.scale,135)
                self.assertLess(page[2].x+36,page[3].x)
            self.assertIsInstance(self.server.note,tuple)
            self.server.handle(self.header,"state")
            screen.update(self.light,"MQTT TLS",note=self.server.note)
            self.assertIs(display.show.call_args.args[0],screen.dashboard)
            self.assertIn("PHONE",screen.header.text)
            self.assertIsNone(screen.pairing)

    def test_phone_modes_match_firmware(self):
        import re
        options = re.findall(r"<option>([^<]+)</option>", phone.PAGE.decode())
        self.assertEqual(options, list(app.MODES))
        self.assertEqual(self.server.handle(self.header, "mode=5")[0], 200)
        self.assertEqual(self.light.mode, app.WELDING)

    def test_actions(self):
        for cmd in ["color=#1234ab","level=22","mode=4","speed=6"]:
            self.assertEqual(self.server.handle(self.header,cmd)[0],200)
        for cmd in ["speed=2","level=101","mode=9","color=abcdef","bad=1"]:
            self.assertEqual(self.server.handle(self.header,cmd)[0],400)
        self.assertEqual(self.server.handle(self.header,"state")[1],b'[22,4,6,"#1234ab"]')
        net=app.Network(self.light,Radio(),CONFIG,lambda _:Client())
        net.controls=self.controls
        net.poll(0)
        for i in range(4):
            self.controls.flush(net,app.time.monotonic()+5+i*4)
            topic,value=net.client.messages[-1]
            net.message(net.client,topic,value)
        self.assertFalse(self.controls.pending)
        self.server.handle(self.header,"power")
        self.assertEqual(self.light.brightness,0)

    def test_chord(self):
        b = app.Buttons.__new__(app.Buttons)
        b.controls = Mock()
        b.clock = lambda: 1700
        b.keys = [Mock(),Mock()]
        b.keys[0].events.get.return_value=None
        b.keys[1].events.get.side_effect=[NS(key_number=i,pressed=True,timestamp=i*50)
                                          for i in range(2)]+[None,None]
        b.down=[None]*3
        b.fired=[False]*3
        b.chord=False
        self.assertTrue(b.poll())
        self.assertFalse(b.poll())
        b.controls.press.assert_not_called()

    def test_partial_request(self):
        peer = Mock()
        server = self.server
        server.listener.accept.return_value = (peer,None)
        chunks=[(self.header+"\r\nContent-Length: 5\r\n\r\nst").encode(),b"ate"]
        def read(buf):
            data=chunks.pop(0)
            buf[:len(data)]=data
            return len(data)
        peer.recv_into.side_effect=read
        peer.send.side_effect=len
        for _ in range(3):
            server.poll("test.local")
        self.assertIn(b'HTTP/1.1 200',peer.send.call_args.args[0])
        self.assertIsNone(server.peer)
