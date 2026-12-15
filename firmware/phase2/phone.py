# SPDX-License-Identifier: MIT
"""Temporary local control for a trusted LAN. No external assets or credentials."""
import os
import time

PAGE = b"""<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>FeatherRGB</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0c121a;color:#f6f9ff;font:17px system-ui}
main{max-width:440px;margin:auto;padding:32px 22px}h1{letter-spacing:-1px}
small,output{color:#8ef3ca}label{display:block;margin:20px 0 6px}
button,input,select{width:100%;font:inherit;border-radius:14px;padding:13px;color:inherit;
background:#1b2635;border:1px solid #39506b;accent-color:#8ef3ca;min-height:48px}
button{background:#8ef3ca;color:#10201e;font-weight:bold;margin-top:14px}
input[type=color]{height:65px;padding:5px}input[type=range]{padding:0}
output{float:right}#msg{min-height:28px;color:#ffd184}p{line-height:1.45}
</style><main><small>LOCAL LIGHTING</small><h1>FeatherRGB</h1>
<form id=pair><label for=pin>Enter the PIN shown on the Feather</label>
<input id=pin type=password inputmode=numeric maxlength=6 required autocomplete=off>
<button>Connect</button></form>
<section id=panel hidden><button id=power>Toggle power</button>
<label for=mode>Mode</label><select id=mode><option>Solid</option><option>Breathe</option>
<option>Candle</option><option>Fireplace</option><option>Aurora</option><option>Welding</option></select>
<label for=level>Brightness <output id=lv></output></label><input type=range id=level min=0 max=100>
<label for=speed>Speed <output id=sv></output></label><input type=range id=speed min=3 max=30>
<label for=color>Picker color</label><input id=color type=color>
<p>Solid and Breathe use this color. Black switches off every mode.</p>
<button id=refresh>Refresh settings</button></section><p role=status id=msg></p></main>
<script>
const el=id=>document.getElementById(id);
let busy=false;
function labels(){el('lv').value=el('level').value+'%';el('sv').value=el('speed').value}
async function request(action){
 if(busy)return;
 busy=true;el('panel').inert=true;el('msg').textContent='Connecting...';
 try{
 const res=await fetch('/control',{method:'POST',headers:{'X-Feather':el('pin').value},body:action});
 if(!res.ok)throw Error('Check the PIN or reopen phone control on the Feather.');
 const [level,mode,speed,color]=await res.json();
 el('level').value=level;el('mode').selectedIndex=mode;el('speed').value=speed;el('color').value=color;
 el('power').textContent=level?'Switch off':'Restore brightness';
 labels();el('pair').hidden=true;el('panel').hidden=false;el('msg').textContent='Connected locally';
 }catch(e){el('msg').textContent=e.message;el('pair').hidden=false;el('panel').hidden=true}
 finally{busy=false;el('panel').inert=false}
}
el('pair').onsubmit=e=>{e.preventDefault();request('state')};
for(const key of ['level','speed','color','mode']){
 el(key).oninput=labels;
 el(key).onchange=e=>request(key+'='+(key==='mode'?e.target.selectedIndex:e.target.value))
}
el('power').onclick=()=>request('power');el('refresh').onclick=()=>request('state');
</script></html>"""


class Phone:
    def __init__(self, pool, controls):
        self.pool = pool
        self.controls = controls
        self.listener = self.peer = None
        self.address = self.pin = None
        self.note = ""

    def close_peer(self):
        if self.peer:
            self.peer.close()
            self.peer = None

    def close(self):
        self.close_peer()
        if self.listener:
            self.listener.close()
        self.listener = self.pin = self.address = None
        self.note = ""

    def toggle(self, address):
        if self.listener:
            self.close()
            return
        if not address:
            self.note = "Phone needs WiFi"
            return
        self.address = str(address)
        self.listener = self.pool.socket(self.pool.AF_INET, self.pool.SOCK_STREAM)
        self.listener.settimeout(0)
        self.listener.bind((self.address, 8080))
        self.listener.listen(2)
        self.pin = "%06d" % (int.from_bytes(os.urandom(3), "big") % 1000000)
        self.failures = 0
        self.expires = time.monotonic() + 600
        self.note = (self.address, self.pin)
        print("FeatherRGB phone ready")

    def handle(self, header, body):
        lines = header.split("\r\n")
        method, path, version = lines[0].split()
        fields = {}
        for line in lines[1:]:
            name, value = line.split(":", 1)
            fields[name.lower()] = value.strip()
        host = self.address + ":8080"
        if fields.get("host") != host or fields.get("origin", "http://"+host) != "http://"+host:
            return 403, b""
        if method == "GET" and path == "/":
            return 200, PAGE
        if method != "POST" or path != "/control":
            return 404, b""
        if fields.get("x-feather") != self.pin:
            self.failures += 1
            return 403, b""
        self.expires = time.monotonic() + 600
        self.note = "Phone connected"
        c = self.controls
        if body == "power":
            c.press(0, False)
        elif body != "state":
            field, val = body.split("=", 1)
            if not c.web(field, val):
                return 400, b""
        light = c.light
        data = '[%d,%d,%d,"#%02x%02x%02x"]' % (
            (light.brightness, light.mode, light.speed) + light.rgb)
        return 200, data.encode()

    def poll(self, address, toggle=False):
        if toggle:
            self.toggle(address)
        if not self.listener:
            return
        now = time.monotonic()
        if now >= self.expires or self.failures >= 5 or str(address) != self.address:
            self.close()
            return
        if self.peer is None:
            try:
                self.peer, _ = self.listener.accept()
            except OSError:
                return
            self.peer.settimeout(0)
            self.deadline = now + 2
            self.data = b""
            self.reply = None
        if now >= self.deadline:
            self.close_peer()
            return
        try:
            if self.reply is not None:
                count = self.peer.send(self.reply)
                self.reply = self.reply[count:]
                if not count or not self.reply:
                    self.close_peer()
                return
            buf = bytearray(1024)
            n = self.peer.recv_into(buf)
            if not n or len(self.data)+n > 3072:
                self.close_peer()
                return
            self.data += bytes(buf[:n])
            if b"\r\n\r\n" not in self.data:
                return
            header, body = self.data.split(b"\r\n\r\n", 1)
            header = header.decode("utf-8")
            length = 0
            for line in header.split("\r\n"):
                if line.lower().startswith("content-length:"):
                    length = int(line.split(":",1)[1])
            if len(body) < length:
                return
            if length != len(body) or length > 32:
                self.close_peer()
                return
            status, data = self.handle(header, body.decode("utf-8"))
            mime = "text/html" if data is PAGE else "application/json"
            self.reply = ("HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
                          "Cache-Control: no-store\r\nX-Frame-Options: DENY\r\n"
                          "Connection: close\r\n\r\n" % (
                              status, "OK" if status == 200 else "Error", mime, len(data))).encode()+data
        except OSError as exc:
            if exc.errno not in (11, 35):
                self.close_peer()
        except (ValueError, UnicodeError):
            self.close_peer()
