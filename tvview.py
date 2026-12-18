import base64
import collections
import ctypes
import hashlib
import io
import json
import os
import queue
import re
import select
import shutil
import http.server
import socket
import struct
import subprocess
import sys
import threading
import time
import tkinter as tk
import zlib
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse, quote
from ctypes import wintypes
from tkinter import messagebox, simpledialog, ttk

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import qrcode
from PIL import Image, ImageTk

from gravar import Gravador
import definicoes as dfn

if getattr(sys, "frozen", False):
    RECURSOS = sys._MEIPASS
    DADOS = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "TV no PC")
else:
    RECURSOS = os.path.dirname(os.path.abspath(__file__))
    DADOS = RECURSOS
os.makedirs(DADOS, exist_ok=True)


def find_adb():
    for c in (os.environ.get("ADB"), os.path.join(RECURSOS, "ferramentas", "adb.exe"),
              shutil.which("adb"), r"C:\scrcpy\adb.exe",
              os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Android\Sdk\platform-tools\adb.exe")):
        if c and os.path.exists(c):
            return c
    return "adb"


ADB = find_adb()
BASE = RECURSOS
CONF = os.path.join(DADOS, "tvs.json")
PRINTS = os.path.join(DADOS, "prints")
GRAVACOES = os.path.join(DADOS, "gravacoes")
REC_FPS = 10
FILES = (("cap.jar", "/data/local/tmp/cap.jar"), ("libfast.so", "/data/local/tmp/libfast.so"),
         ("agenda.sh", "/data/local/tmp/agenda.sh"))
W, H, Q, FPS = 1280, 720, 75, 15
PORTA_MOVEL = 8787
TV_W, TV_H = 1280, 720
CAST_GAIN_DB = 18
DECIM = 2
AUDIO_RATE = 48000 // DECIM
PREBUF_MS = 200
MAX_MS = 700
PACE_MS = 90
NOWIN = 0x08000000

BG = "#15171a"
PANEL = "#1c1f23"
BTN = "#2a2e34"
BTN_H = "#383d45"
FG = "#e8eaed"
DIM = "#9aa0a6"
ACC = "#c4527a"

PAGINA_MOVEL = """<!doctype html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1, user-scalable=no">
<title>TV</title>
<style>
body{background:#15171a;color:#e8eaed;font-family:Segoe UI,Arial,sans-serif;margin:0;padding:0}
img{width:100%;display:block;background:#000}
.barra{display:flex;flex-wrap:wrap;gap:8px;padding:10px}
button{background:#2a2e34;color:#e8eaed;border:0;border-radius:6px;padding:14px 16px;font-size:16px;flex:0 0 auto}
button:active{background:#383d45}
#tela.cheio{position:fixed;inset:0;z-index:50;background:#000;display:flex;flex-direction:column}
#tela.cheio img{flex:1;min-height:0;width:100%;height:auto;object-fit:contain}
#tela.cheio .barra{background:rgba(21,23,26,.9)}
</style></head>
<body>
<div id="tela">
<img src="/stream">
<audio id="som" preload="none"></audio>
<div class="barra">
<button id="btsom" onclick="ligarSom()">&#128266; Som</button>
<button onclick="cheio()">&#9974; Ecrã inteiro</button>
<button onclick="k('vol_down')">&minus;</button>
<button onclick="k('vol_up')">+</button>
<button onclick="k('mute')">Silenciar</button>
<button onclick="k('home')">Início</button>
<button onclick="k('back')">Voltar</button>
<button onclick="k('menu')">Menu</button>
<button onclick="k('left')">&#9664;</button>
<button onclick="k('up')">&#9650;</button>
<button onclick="k('down')">&#9660;</button>
<button onclick="k('right')">&#9654;</button>
<button onclick="k('ok')">OK</button>
<button onclick="k('entrada')">Entrada</button>
<button onclick="k('ch_down')">Canal &minus;</button>
<button onclick="k('ch_up')">Canal +</button>
<button onclick="k('apagar')">Apagar ecrã</button>
<button onclick="k('repouso')">Repouso</button>
</div>
</div>
<script>
function k(nome){ fetch('/k?nome=' + nome); }
function ligarSom(){
  var a = document.getElementById('som');
  if (!a.src){ a.src = '/audio?' + Date.now(); }
  a.play().then(function(){
    document.getElementById('btsom').textContent = 'Som (ligado)';
  }).catch(function(){});
}
function cheio(){
  var t = document.getElementById('tela');
  if (t.classList.contains('cheio')){ sairCheio(); return; }
  t.classList.add('cheio');
  if (document.documentElement.requestFullscreen){
    document.documentElement.requestFullscreen().catch(function(){});
  }
  if (screen.orientation && screen.orientation.lock){
    screen.orientation.lock('landscape').catch(function(){});
  }
}
function sairCheio(){
  document.getElementById('tela').classList.remove('cheio');
  if (document.fullscreenElement && document.exitFullscreen){ document.exitFullscreen().catch(function(){}); }
  if (screen.orientation && screen.orientation.unlock){ try{ screen.orientation.unlock(); }catch(e){} }
}
document.addEventListener('fullscreenchange', function(){
  if (!document.fullscreenElement){ document.getElementById('tela').classList.remove('cheio'); }
});
</script>
</body></html>"""


class ServidorMovel(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def cabecalho_wav(rate, canais=2, bits=16):
    bloco = canais * bits // 8
    tam = 0x7FFFFFFF
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", tam, b"WAVE", b"fmt ", 16, 1, canais, rate,
                        rate * bloco, bloco, bits, b"data", tam)


def criar_handler(senha, obter_jpeg, acoes, audio_rate, novo_ouvinte_audio, fechar_ouvinte_audio):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def autenticado(self):
            if not senha:
                return False
            auth = self.headers.get("Authorization", "")
            if not auth.startswith("Basic "):
                return False
            try:
                decodificado = base64.b64decode(auth[6:]).decode("utf-8", "ignore")
            except Exception:
                return False
            return decodificado.rpartition(":")[2] == senha

        def pedir_senha(self):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="TV"')
            self.end_headers()

        def do_GET(self):
            if not self.autenticado():
                self.pedir_senha()
                return
            caminho = urlparse(self.path).path
            if caminho == "/":
                corpo = PAGINA_MOVEL.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)
            elif caminho == "/stream":
                self.servir_stream()
            elif caminho == "/audio":
                self.servir_audio()
            elif caminho == "/k":
                qs = parse_qs(urlparse(self.path).query)
                nome = (qs.get("nome") or [""])[0]
                fn = acoes.get(nome)
                if fn:
                    try:
                        fn()
                    except Exception:
                        pass
                self.send_response(204)
                self.end_headers()
            else:
                self.send_response(404)
                self.end_headers()

        def servir_stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=quadro")
            self.end_headers()
            ultimo = None
            try:
                while True:
                    data = obter_jpeg()
                    if data is None or data is ultimo:
                        time.sleep(0.05)
                        continue
                    ultimo = data
                    self.wfile.write(b"--quadro\r\n")
                    self.wfile.write(b"Content-Type: image/jpeg\r\n")
                    self.wfile.write(f"Content-Length: {len(data)}\r\n\r\n".encode())
                    self.wfile.write(data)
                    self.wfile.write(b"\r\n")
            except Exception:
                return

        def servir_audio(self):
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            q = novo_ouvinte_audio()
            try:
                self.wfile.write(cabecalho_wav(audio_rate))
                while True:
                    try:
                        data = q.get(timeout=1)
                    except queue.Empty:
                        continue
                    self.wfile.write(data)
            except Exception:
                pass
            finally:
                fechar_ouvinte_audio(q)
    return Handler


def ip_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return None
    finally:
        s.close()


def url_movel(ip, porta, senha):
    userinfo = f"qualquer:{quote(senha, safe='')}@" if senha else ""
    return f"http://{userinfo}{ip}:{porta}/"


def mostrar_qr(root, url):
    try:
        img = qrcode.make(url).convert("RGB").resize((320, 320), Image.NEAREST)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        foto = None
    jan = tk.Toplevel(root)
    jan.title("Ver no telemóvel")
    jan.configure(bg=PANEL)
    jan.transient(root)
    tk.Label(jan, text="Aponta a câmara do telemóvel a este código:", bg=PANEL, fg=FG,
             font=("Segoe UI", 11)).pack(padx=24, pady=(18, 10))
    if foto is not None:
        lbl = tk.Label(jan, image=foto, bg=PANEL)
        lbl.image = foto
        lbl.pack(padx=24, pady=4)
    tk.Label(jan, text="Ou escreve isto no navegador do telemóvel:", bg=PANEL, fg=DIM,
             font=("Segoe UI", 9)).pack(pady=(14, 2))
    e = tk.Entry(jan, bg=BTN, fg=FG, justify="center", bd=0, font=("Segoe UI", 10), readonlybackground=BTN)
    e.insert(0, url)
    e.configure(state="readonly")
    e.pack(padx=24, pady=(0, 18), fill="x")
    mkbtn(jan, "Fechar", jan.destroy).pack(pady=(0, 18))


KEY = {
    "up": 19, "down": 20, "left": 21, "right": 22, "ok": 23,
    "home": 3, "back": 4, "menu": 82, "power": 26,
    "vol_up": 24, "vol_down": 25, "mute": 164,
    "input": 178, "ch_up": 166, "ch_down": 167, "play": 85,
}


def run(args, timeout=8):
    return subprocess.run(args, capture_output=True, timeout=timeout, creationflags=NOWIN)


def load_tvs():
    try:
        with open(CONF, encoding="utf-8") as f:
            tvs = json.load(f)
        if isinstance(tvs, list):
            return tvs
    except Exception:
        pass
    return []


def save_tvs(tvs):
    tmp = CONF + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(tvs, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONF)


def update_tv(name, **kv):
    tvs = load_tvs()
    for t in tvs:
        if t["nome"] == name:
            t.update(kv)
    save_tvs(tvs)


def norm_mac(m):
    return m.strip().lower().replace("-", ":")


def arp_table():
    try:
        out = run(["arp", "-a"], timeout=6).stdout.decode("cp850", "ignore")
    except Exception:
        return {}
    pairs = re.findall(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F]{2}(?:-[0-9a-fA-F]{2}){5})", out)
    return {ip: norm_mac(mac) for ip, mac in pairs}


def port_open(ip, port=5555, t=0.6):
    try:
        with socket.create_connection((ip, port), timeout=t):
            return True
    except OSError:
        return False


def prefixes(extra_ip=None):
    pre = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        pre.append(s.getsockname()[0].rsplit(".", 1)[0])
        s.close()
    except Exception:
        pass
    if extra_ip:
        p = extra_ip.rsplit(".", 1)[0]
        if p not in pre:
            pre.append(p)
    return pre


def scan(pre):
    ips = [f"{p}.{i}" for p in pre for i in range(1, 255)]
    with ThreadPoolExecutor(96) as ex:
        res = list(ex.map(lambda ip: ip if port_open(ip, t=0.5) else None, ips))
    return [r for r in res if r]


def locate(tv, deep=True):
    macs = set(norm_mac(m) for m in tv.get("macs", []))
    ip = tv.get("ip")
    if ip and port_open(ip):
        mac = arp_table().get(ip)
        if not macs or mac is None or mac in macs:
            return ip
    for a_ip, m in arp_table().items():
        if m in macs and port_open(a_ip):
            return a_ip
    if not deep:
        return None
    found = scan(prefixes(ip))
    arp = arp_table()
    for f in found:
        if arp.get(f) in macs:
            return f
    return None


PROBE = ("echo MODEL=$(getprop ro.product.model); [ -d /proc/msp ] && echo MSP=1; "
         "cat /sys/class/net/wlan0/address /sys/class/net/eth0/address 2>/dev/null")


def probe_device(serial, ip=None):
    try:
        if ":" in serial:
            run([ADB, "connect", serial], timeout=8)
        r = run([ADB, "-s", serial, "shell", PROBE], timeout=8)
    except Exception:
        return None
    out = r.stdout.decode("utf-8", "ignore")
    err = r.stderr.decode("utf-8", "ignore")
    if "unauthorized" in err or "unauthorized" in out:
        return {"ip": ip, "serial": serial, "estado": "autorizar"}
    lines = [x.strip() for x in out.splitlines() if x.strip()]
    model = next((x[6:] for x in lines if x.startswith("MODEL=")), "")
    if not model:
        return None
    macs = [norm_mac(x) for x in lines if re.fullmatch(r"[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}", x)]
    tipo = "tv" if "MSP=1" in lines else "telemovel"
    return {"ip": ip, "serial": serial, "modelo": model, "macs": macs, "tipo": tipo, "estado": "ok"}


def probe_tv(ip):
    return probe_device(f"{ip}:5555", ip)


def adb_devices():
    try:
        out = run([ADB, "devices"], timeout=8).stdout.decode("utf-8", "ignore")
    except Exception:
        return []
    return [tuple(l.split("\t")[:2]) for l in out.splitlines()[1:] if "\t" in l]


def parse_mdns(out):
    return re.findall(r"_adb-tls-connect\._tcp\.?\s+(\d+\.\d+\.\d+\.\d+):(\d+)", out)


def mdns_detalhe():
    out = run([ADB, "mdns", "services"], timeout=8).stdout.decode("utf-8", "ignore")
    return [(n, k, ip, p) for n, k, ip, p in
            re.findall(r"(\S+)\s+(_adb-tls-(?:pairing|connect)\._tcp)\.?\s+(\d+\.\d+\.\d+\.\d+):(\d+)", out)]


def parear(addr, code):
    try:
        r = run([ADB, "pair", addr, code], timeout=30)
        return (r.stdout + r.stderr).decode("utf-8", "ignore")
    except Exception as e:
        return str(e)


class Fluxo(tk.Frame):
    def __init__(self, pai, **kw):
        super().__init__(pai, **kw)
        self.grupos = []
        self.largura = 0
        self.bind("<Configure>", self._conf)

    def juntar_grupo(self, g):
        self.grupos.append(g)
        self.after(80, self.arrumar)

    def _conf(self, ev):
        if ev.width != self.largura:
            self.largura = ev.width
            self.after_idle(self.arrumar)

    def arrumar(self):
        w = self.winfo_width()
        if w < 50:
            return
        x = y = alt = 0
        for g in self.grupos:
            gw, gh = g.winfo_reqwidth(), g.winfo_reqheight()
            if x > 0 and x + gw > w:
                x = 0
                y += alt + 6
                alt = 0
            g.place(x=x, y=y)
            x += gw + 18
            alt = max(alt, gh)
        total = y + alt
        if int(self.cget("height")) != total:
            self.configure(height=total)


def mdns_services():
    try:
        return parse_mdns(run([ADB, "mdns", "services"], timeout=8).stdout.decode("utf-8", "ignore"))
    except Exception:
        return []


def find_scrcpy():
    for c in (os.environ.get("SCRCPY"), os.path.join(RECURSOS, "ferramentas", "scrcpy.exe"),
              shutil.which("scrcpy"), r"C:\scrcpy\scrcpy.exe"):
        if c and os.path.exists(c):
            return c
    return None


def phone_serial(entry):
    macs = {norm_mac(m) for m in entry.get("macs", [])}
    ip = entry.get("ip")
    cand = [s for s, st in adb_devices() if st == "device"]
    cand += [f"{mip}:{port}" for mip, port in mdns_services()]
    if ip:
        cand.append(f"{ip}:5555")
    seen = set()
    for s in cand:
        if s in seen:
            continue
        seen.add(s)
        if macs:
            try:
                if ":" in s:
                    run([ADB, "connect", s], timeout=6)
                r = run([ADB, "-s", s, "shell", "cat /sys/class/net/wlan0/address"], timeout=6)
            except Exception:
                continue
            if norm_mac(r.stdout.decode("utf-8", "ignore").strip()) in macs:
                return s
        elif ip and s.startswith(f"{ip}:"):
            try:
                run([ADB, "connect", s], timeout=6)
            except Exception:
                continue
            return s
    serial = entry.get("serial")
    if serial and ":" not in serial and serial in {s for s, st in adb_devices() if st == "device"}:
        return serial
    return None


def launch_phone(entry):
    sc = find_scrcpy()
    if not sc:
        return "Não encontrei o scrcpy. Instala-o ou define a variável SCRCPY."
    serial = phone_serial(entry)
    if not serial:
        return "Não encontrei este telemóvel. Liga-o ao PC por cabo ou ativa a depuração sem fios."
    subprocess.Popen([sc, "-s", serial, "--window-title", entry["nome"]], creationflags=NOWIN)
    return None


def guard_port(tv):
    key = (tv.get("macs") or [tv["nome"]])[0]
    return 41000 + zlib.crc32(key.encode()) % 9000


def is_open(tv):
    return port_open("127.0.0.1", guard_port(tv), t=0.3)


def spawn(*args):
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        alt = exe[:-10] + "pythonw.exe"
        if os.path.exists(alt):
            exe = alt
    subprocess.Popen([exe, "-I", os.path.abspath(__file__), *args], cwd=BASE, creationflags=NOWIN)


def mkbtn(parent, text, cmd, width=None, bg=PANEL):
    b = tk.Button(parent, text=text, command=cmd, bg=BTN, fg=FG, activebackground=BTN_H, activeforeground=FG,
                  relief="flat", bd=0, padx=12, pady=7, font=("Segoe UI", 10), takefocus=0, cursor="hand2",
                  highlightthickness=0)
    if width:
        b.configure(width=width)
    b.bind("<Enter>", lambda e: b.configure(bg=BTN_H))
    b.bind("<Leave>", lambda e: b.configure(bg=BTN))
    return b


def mklabel(parent, text, dim=False, size=10, bg=PANEL):
    return tk.Label(parent, text=text, bg=bg, fg=DIM if dim else FG, font=("Segoe UI", size))


def chooser():
    root = tk.Tk()
    root.title("Dispositivos")
    root.configure(bg=PANEL)
    root.minsize(420, 200)
    box = tk.Frame(root, bg=PANEL)
    box.pack(fill="both", expand=True, padx=16, pady=14)
    found_box = tk.Frame(root, bg=PANEL)
    found_box.pack(fill="x", padx=16)
    foot = tk.Frame(root, bg=PANEL)
    foot.pack(fill="x", padx=16, pady=(6, 14))
    status = mklabel(foot, "", dim=True)
    st = {"found": [], "msg": ""}

    def draw():
        for w in box.winfo_children():
            w.destroy()
        mklabel(box, "Os teus dispositivos", size=12).pack(anchor="w", pady=(0, 8))
        if not load_tvs():
            mklabel(box, "Ainda não juntaste nenhum. Carrega em \"Procurar na rede\".", dim=True).pack(anchor="w")
        for tv in load_tvs():
            row = tk.Frame(box, bg=PANEL)
            row.pack(fill="x", pady=3)
            phone = tv.get("tipo") == "telemovel"
            mklabel(row, tv["nome"], size=11).pack(side="left")
            extra = ("telemóvel   " if phone else "") + (tv.get("ip") or "")
            if not phone and is_open(tv):
                extra += "   aberta"
            mklabel(row, "   " + extra, dim=True).pack(side="left")
            mkbtn(row, "Remover", lambda t=tv: remove(t)).pack(side="right", padx=(6, 0))
            mkbtn(row, "Abrir", lambda t=tv: open_entry(t)).pack(side="right")
        for w in found_box.winfo_children():
            w.destroy()
        if st["found"]:
            mklabel(found_box, "Encontradas na rede", size=11).pack(anchor="w", pady=(4, 6))
        for f in st["found"]:
            row = tk.Frame(found_box, bg=PANEL)
            row.pack(fill="x", pady=3)
            if f["estado"] == "autorizar":
                mklabel(row, f"{f.get('ip') or f.get('serial')}   aceita o pedido de depuração no ecrã e procura de novo", dim=True).pack(side="left")
            else:
                kind = "TV" if f["tipo"] == "tv" else "telemóvel"
                mklabel(row, f"{f['modelo']}   {kind}   {f.get('ip') or 'cabo USB'}", dim=True).pack(side="left")
                mkbtn(row, "Juntar", lambda x=f: add(x)).pack(side="right")
        status.configure(text=st["msg"])

    def remove(tv):
        if messagebox.askyesno("TVs", f"Tirar \"{tv['nome']}\" da lista?", parent=root):
            save_tvs([t for t in load_tvs() if t["nome"] != tv["nome"]])
            draw()

    def open_entry(t):
        if t.get("tipo") != "telemovel":
            spawn(t["nome"])
            return
        st["msg"] = "a abrir o telemóvel..."
        draw()

        def work():
            erro = launch_phone(t)
            st["msg"] = erro or ""
            root.after(0, draw)

        threading.Thread(target=work, daemon=True).start()

    def pair():
        ctx = {"cores": (BG, PANEL, BTN, FG, DIM, ACC), "mkbtn": mkbtn, "mklabel": mklabel, "mdns": mdns_detalhe,
               "parear": parear, "depois": lambda: root.after(0, search)}
        dfn.emparelhar(root, ctx)

    def add(f):
        name = simpledialog.askstring("Novo dispositivo", "Nome para este dispositivo (por exemplo Quarto):", parent=root)
        if not name:
            return
        tvs = load_tvs()
        if any(t["nome"] == name for t in tvs):
            messagebox.showinfo("TVs", "Já existe uma TV com esse nome.", parent=root)
            return
        entry = {"nome": name, "ip": f.get("ip"), "macs": f["macs"], "tipo": f["tipo"]}
        if not f.get("ip"):
            entry["serial"] = f["serial"]
        tvs.append(entry)
        save_tvs(tvs)
        st["found"] = [x for x in st["found"] if x is not f]
        draw()

    def search():
        st["msg"] = "a procurar na rede..."
        draw()

        def work():
            tvs = load_tvs()
            known_ips = {t.get("ip") for t in tvs}
            known_macs = {norm_mac(m) for t in tvs for m in t.get("macs", [])}
            pre = prefixes(tvs[0].get("ip") if tvs else None)
            res = []
            infos = []
            tried = set()
            for ip in scan(pre):
                tried.add(f"{ip}:5555")
                infos.append(probe_tv(ip))
            for ip, port in mdns_services():
                if f"{ip}:{port}" not in tried:
                    tried.add(f"{ip}:{port}")
                    infos.append(probe_device(f"{ip}:{port}", ip))
            for serial, state in adb_devices():
                if serial in tried or serial.startswith("emulator"):
                    continue
                if state == "unauthorized":
                    infos.append({"ip": None, "serial": serial, "estado": "autorizar"})
                elif state == "device":
                    infos.append(probe_device(serial, serial.split(":")[0] if ":" in serial else None))
            seen_macs = set()
            for info in infos:
                if not info:
                    continue
                ip = info.get("ip")
                if info["estado"] == "ok" and (set(info["macs"]) & known_macs):
                    for t in tvs:
                        if ip and set(norm_mac(m) for m in t.get("macs", [])) & set(info["macs"]) and t.get("ip") != ip:
                            update_tv(t["nome"], ip=ip)
                    continue
                if info["estado"] == "ok" and ip in known_ips and not info["macs"]:
                    continue
                if info["estado"] == "ok":
                    key = tuple(info["macs"])
                    if key in seen_macs:
                        continue
                    seen_macs.add(key)
                res.append(info)
            st["found"] = res
            st["msg"] = "nenhum dispositivo novo encontrado" if not res else ""
            root.after(0, draw)

        threading.Thread(target=work, daemon=True).start()

    mkbtn(foot, "Procurar na rede", search).pack(side="left")
    mkbtn(foot, "Emparelhar telemóvel", pair).pack(side="left", padx=(6, 0))
    status.pack(side="left", padx=12)
    draw()
    if not load_tvs():
        search()
    root.after(4000, lambda: refresh_loop())

    def refresh_loop():
        try:
            draw()
            root.after(4000, refresh_loop)
        except tk.TclError:
            pass

    root.mainloop()


class Player:
    def __init__(self, rate, state):
        self.rate = rate
        self.state = state
        self.fifo = collections.deque()
        self.size = 0
        self.lock = threading.Lock()
        self.primed = False
        self.stop = False
        self.buf_bytes = rate * 4 * 40 // 1000
        self.winmm = ctypes.WinDLL("winmm")
        self.hwo = ctypes.c_void_p()
        self._setup()
        threading.Thread(target=self._run, daemon=True).start()

    def _setup(self):
        class WAVEFORMATEX(ctypes.Structure):
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD), ("nSamplesPerSec", wintypes.DWORD),
                        ("nAvgBytesPerSec", wintypes.DWORD), ("nBlockAlign", wintypes.WORD),
                        ("wBitsPerSample", wintypes.WORD), ("cbSize", wintypes.WORD)]

        class WAVEHDR(ctypes.Structure):
            pass

        WAVEHDR._fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD), ("dwBytesRecorded", wintypes.DWORD),
                            ("dwUser", ctypes.c_size_t), ("dwFlags", wintypes.DWORD), ("dwLoops", wintypes.DWORD),
                            ("lpNext", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]
        w = self.winmm
        w.waveOutOpen.argtypes = [ctypes.POINTER(ctypes.c_void_p), wintypes.UINT, ctypes.POINTER(WAVEFORMATEX),
                                  ctypes.c_size_t, ctypes.c_size_t, wintypes.DWORD]
        w.waveOutPrepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        w.waveOutWrite.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        w.waveOutUnprepareHeader.argtypes = [ctypes.c_void_p, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        w.waveOutReset.argtypes = [ctypes.c_void_p]
        w.waveOutClose.argtypes = [ctypes.c_void_p]
        fmt = WAVEFORMATEX(1, 2, self.rate, self.rate * 4, 4, 16, 0)
        r = w.waveOutOpen(ctypes.byref(self.hwo), 0xFFFFFFFF, ctypes.byref(fmt), 0, 0, 0)
        if r != 0:
            raise OSError(f"waveOutOpen {r}")
        self.bufs = [ctypes.create_string_buffer(self.buf_bytes) for _ in range(8)]
        self.hdrs = []
        for b in self.bufs:
            h = WAVEHDR()
            h.lpData = ctypes.cast(b, ctypes.c_void_p)
            h.dwBufferLength = self.buf_bytes
            w.waveOutPrepareHeader(self.hwo, ctypes.byref(h), ctypes.sizeof(h))
            self.hdrs.append(h)

    def feed(self, data):
        with self.lock:
            self.fifo.append(data)
            self.size += len(data)
            limit = self.rate * 4 * MAX_MS // 1000
            while self.size > limit and len(self.fifo) > 1:
                self.size -= len(self.fifo.popleft())

    def _take(self, n):
        out = bytearray()
        with self.lock:
            while len(out) < n and self.fifo:
                c = self.fifo.popleft()
                need = n - len(out)
                if len(c) > need:
                    self.fifo.appendleft(c[need:])
                    c = c[:need]
                out += c
                self.size -= len(c)
        return bytes(out)

    def _run(self):
        pre = self.rate * 4 * PREBUF_MS // 1000
        S = self.state
        while not self.stop:
            idle = True
            for i, h in enumerate(self.hdrs):
                if h.dwFlags & 0x10:
                    continue
                with self.lock:
                    have = self.size
                if not self.primed:
                    if have < pre:
                        continue
                    self.primed = True
                data = self._take(self.buf_bytes)
                if len(data) < self.buf_bytes:
                    data = data + bytes(self.buf_bytes - len(data))
                    self.primed = False
                if S["pc_mute"] or S["pc_gain"] != 1.0:
                    g = 0.0 if S["pc_mute"] else S["pc_gain"]
                    arr = np.frombuffer(data, dtype=np.int16).astype(np.float32) * g
                    data = np.clip(arr, -32768, 32767).astype(np.int16).tobytes()
                ctypes.memmove(self.bufs[i], data, self.buf_bytes)
                self.winmm.waveOutWrite(self.hwo, ctypes.byref(h), ctypes.sizeof(h))
                idle = False
            time.sleep(0.004 if not idle else 0.01)

    def close(self):
        self.stop = True
        try:
            self.winmm.waveOutReset(self.hwo)
            for h in self.hdrs:
                self.winmm.waveOutUnprepareHeader(self.hwo, ctypes.byref(h), ctypes.sizeof(h))
            self.winmm.waveOutClose(self.hwo)
        except Exception:
            pass


def viewer(tv):
    WEB = {"jpeg": None, "ouvintes": [], "lock": threading.Lock()}
    guard = socket.socket()
    try:
        guard.bind(("127.0.0.1", guard_port(tv)))
        guard.listen(4)
    except OSError:
        r = tk.Tk()
        r.withdraw()
        messagebox.showinfo("TV", f"A TV \"{tv['nome']}\" já está aberta noutra janela.")
        r.destroy()
        return

    T = {"serial": None, "ip": None, "ready": False}
    V = {"stop": False, "proc": None, "ok": False, "msg": "a procurar a TV", "epoch": 0, "black_since": None, "rx": 0}
    C = {"sock": None, "port": None, "serial": None}
    A = {"proc": None, "last": 0.0}
    cfgd = dfn.juntar(tv)
    S = {"vol": None, "pc_gain": cfgd["ganho_pc"] / 100.0, "pc_mute": False, "tv_dragging": False, "dark": None,
         "vw": 960, "vh": 540, "full": False}
    raw = queue.Queue(maxsize=3)
    ready = collections.deque()
    plock = threading.Lock()
    wlock = threading.Lock()
    lat = collections.deque(maxlen=60)
    pace = {"ms": PACE_MS}
    holder = {"player": None}
    rec = {"g": None, "msg": "", "msg_ate": 0.0}

    def adb(*args, timeout=8):
        return run([ADB, "-s", T["serial"], *args], timeout=timeout)

    def set_target(ip):
        T["ip"] = ip
        T["serial"] = f"{ip}:5555"
        if ip != tv.get("ip"):
            tv["ip"] = ip
            try:
                update_tv(tv["nome"], ip=ip)
            except Exception:
                pass

    def prepare():
        try:
            run([ADB, "connect", T["serial"]], timeout=8)
            adb("shell", "for p in $(pidof app_process); do tr '\\0' ' ' < /proc/$p/cmdline | grep -qE 'bin (Cap|Som) ' && kill $p; done", timeout=8)
            r = adb("shell", "md5sum " + " ".join(rp for _, rp in FILES) + " 2>/dev/null", timeout=8)
            remote = {p: h for h, p in re.findall(r"([0-9a-f]{32})\s+(\S+)", r.stdout.decode("utf-8", "ignore"))}
            for local, rp in FILES:
                lp = os.path.join(BASE, local)
                with open(lp, "rb") as f:
                    h = hashlib.md5(f.read()).hexdigest()
                if remote.get(rp) != h:
                    adb("push", lp, rp, timeout=60)
            adb("shell", "[ -f /data/local/tmp/agenda.pid ] && kill $(cat /data/local/tmp/agenda.pid) 2>/dev/null; "
                         "rm -f /data/local/tmp/agenda.pid; "
                         "nohup setsid sh /data/local/tmp/agenda.sh </dev/null >/dev/null 2>&1 &", timeout=8)
            return True
        except Exception:
            return False

    def find():
        while not V["stop"]:
            V["msg"] = "a procurar a TV na rede"
            ip = locate(tv, deep=True)
            if ip:
                set_target(ip)
                V["msg"] = "a ligar"
                if prepare():
                    return True
            V["msg"] = "TV desligada ou fora da rede. A tentar de novo"
            for _ in range(40):
                if V["stop"]:
                    return False
                time.sleep(0.1)
        return False

    def boot():
        if not find():
            return
        T["ready"] = True
        for fn in (video_loop, decode_loop, audio_loop, volume_poll, command_loop):
            threading.Thread(target=fn, daemon=True).start()

    def send(line):
        sk = C["sock"]
        if sk is None:
            return
        try:
            with wlock:
                sk.sendall((line + "\n").encode())
        except Exception:
            C["sock"] = None
            try:
                sk.close()
            except Exception:
                pass

    def command_loop():
        while not V["stop"]:
            if C["sock"] is None or C["serial"] != T["serial"]:
                if C["sock"] is not None:
                    try:
                        C["sock"].close()
                    except Exception:
                        pass
                    C["sock"] = None
                try:
                    if C["port"] is None or C["serial"] != T["serial"]:
                        r = adb("forward", "tcp:0", "tcp:7777")
                        C["port"] = int(r.stdout.decode().strip().splitlines()[-1])
                        C["serial"] = T["serial"]
                    sk = socket.create_connection(("127.0.0.1", C["port"]), timeout=3)
                    sk.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    sk.settimeout(None)
                    C["sock"] = sk
                except Exception:
                    C["port"] = None
                    time.sleep(2)
                    continue
            try:
                r, _, _ = select.select([C["sock"]], [], [], 0)
                if r and C["sock"].recv(1) == b"":
                    C["sock"].close()
                    C["sock"] = None
            except Exception:
                C["sock"] = None
            time.sleep(1)

    def video_loop():
        fails = 0
        while not V["stop"]:
            cmd = [ADB, "-s", T["serial"], "exec-out",
                   f"CLASSPATH=/data/local/tmp/cap.jar app_process /system/bin Cap stream "
                   f"{dfn.tamanho(cfgd)[0]} {dfn.tamanho(cfgd)[1]} {cfgd['jpeg']} {cfgd['fps']} 2"]
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        creationflags=NOWIN)
            except Exception:
                time.sleep(3)
                continue
            V["proc"] = proc
            V["epoch"] += 1
            epoch = V["epoch"]
            with plock:
                lat.clear()
            got = 0
            f = proc.stdout
            try:
                while not V["stop"]:
                    head = f.read(12)
                    if len(head) < 12:
                        break
                    n, seq, ms = struct.unpack(">III", head)
                    if n > 4_000_000:
                        break
                    data = f.read(n)
                    if len(data) < n:
                        break
                    now = time.time() * 1000
                    got += 1
                    V["rx"] += 1
                    V["ok"] = True
                    item = (epoch, ms, now, data)
                    try:
                        raw.put_nowait(item)
                    except queue.Full:
                        try:
                            raw.get_nowait()
                        except queue.Empty:
                            pass
                        raw.put_nowait(item)
            except Exception:
                pass
            V["ok"] = False
            try:
                proc.kill()
            except Exception:
                pass
            if V["stop"]:
                return
            fails = 0 if got else fails + 1
            V["msg"] = "ligação perdida. A tentar de novo"
            if fails >= 2:
                find()
                fails = 0
            else:
                run([ADB, "connect", T["serial"]], timeout=8)
                time.sleep(2)

    def decode_loop():
        while not V["stop"]:
            try:
                epoch, ms, arr, data = raw.get(timeout=0.5)
            except queue.Empty:
                continue
            WEB["jpeg"] = data
            g = rec["g"]
            if g is not None and epoch == V["epoch"]:
                g.quadro(data)
            try:
                img = Image.open(io.BytesIO(data))
                img.load()
                img = img.convert("RGB")
            except Exception:
                continue
            dark = np.asarray(img.reduce(32)).max() < 28
            if dark:
                if V["black_since"] is None:
                    V["black_since"] = time.time()
            else:
                V["black_since"] = None
            tw, th = max(S["vw"], 2), max(S["vh"], 2)
            r = min(tw / img.width, th / img.height)
            dw, dh = max(1, int(img.width * r)), max(1, int(img.height * r))
            if (dw, dh) == img.size:
                shown = img
            else:
                shown = img.resize((dw, dh), Image.BICUBIC if r > 1 else Image.BILINEAR)
            with plock:
                lat.append(arr - ms)
                if len(lat) >= 10:
                    base = min(lat)
                    spread = sorted(x - base for x in lat)
                    pace["ms"] = int(max(40, min(160, spread[int(len(spread) * 0.9)] + 30)))
                ready.append((epoch, ms, shown, img, (tw, th, dw, dh)))
                while len(ready) > 6:
                    ready.popleft()

    def audio_loop():
        try:
            holder["player"] = Player(AUDIO_RATE, S)
        except Exception:
            return
        player = holder["player"]
        while not V["stop"]:
            cmd = [ADB, "-s", T["serial"], "exec-out",
                   f"CLASSPATH=/data/local/tmp/cap.jar app_process /system/bin Som {CAST_GAIN_DB} {DECIM}"]
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        creationflags=NOWIN)
            except Exception:
                time.sleep(3)
                continue
            A["proc"] = proc
            try:
                while not V["stop"]:
                    d = proc.stdout.read(3840)
                    if not d:
                        break
                    A["last"] = time.time()
                    player.feed(d)
                    with WEB["lock"]:
                        for q in WEB["ouvintes"]:
                            try:
                                q.put_nowait(d)
                            except queue.Full:
                                pass
                    g = rec["g"]
                    if g is not None:
                        g.audio(d)
            except Exception:
                pass
            try:
                proc.kill()
            except Exception:
                pass
            if not V["stop"]:
                time.sleep(3)

    def volume_poll():
        while not V["stop"]:
            try:
                r = adb("shell", "cmd media_session volume --stream 3 --get; grep -o 'bl_enable *:[A-Z]*' /proc/msp/panel",
                        timeout=8)
                m = re.search(rb"volume is (\d+) in range", r.stdout)
                if m and not S["tv_dragging"]:
                    S["vol"] = int(m.group(1))
                b = re.search(rb"bl_enable *:([A-Z]+)", r.stdout)
                if b:
                    S["dark"] = b.group(1) == b"FALSE"
            except Exception:
                pass
            for _ in range(30):
                if V["stop"]:
                    return
                time.sleep(0.1)

    threading.Thread(target=boot, daemon=True).start()

    root = tk.Tk()
    root.title(tv["nome"])
    root.geometry("1180x800")
    root.configure(bg=BG)
    root.minsize(430, 450)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Tv.Horizontal.TScale", background="#aab0b8", troughcolor=BTN, bordercolor=PANEL,
                    lightcolor="#aab0b8", darkcolor="#aab0b8", gripcount=0)
    style.map("Tv.Horizontal.TScale", background=[("active", "#ffffff")])

    bar = tk.Frame(root, bg=PANEL)
    bar.pack(side="bottom", fill="x")
    video = tk.Label(root, bg="black", bd=0)
    video.pack(fill="both", expand=True)
    status = tk.Label(root, text="", bg="black", fg=DIM, font=("Segoe UI", 11))

    def mkscale(parent, lo, hi, length):
        return ttk.Scale(parent, from_=lo, to=hi, orient="horizontal", length=length, style="Tv.Horizontal.TScale",
                         takefocus=0)

    def press(name, n=1):
        code = KEY[name]
        send(f"K {code}" if n == 1 else f"KR {code} {n}")

    def set_tv_volume(target):
        target = max(0, min(100, int(target)))
        cur = S["vol"]
        if cur is None:
            return
        d = target - cur
        if d == 0:
            return
        press("vol_up" if d > 0 else "vol_down", abs(d))
        S["vol"] = target

    def step_volume(delta):
        cur = S["vol"] if S["vol"] is not None else 0
        set_tv_volume(cur + delta)

    flow = Fluxo(bar, bg=PANEL)
    flow.pack(fill="x", padx=12, pady=8)

    def grupo():
        g = tk.Frame(flow, bg=PANEL)
        flow.juntar_grupo(g)
        return g

    g_vol = grupo()
    mklabel(g_vol, "Volume da TV").pack(side="left")
    mkbtn(g_vol, "\u2212", lambda: step_volume(-5)).pack(side="left", padx=(10, 4))
    tv_scale = mkscale(g_vol, 0, 100, 120)
    tv_scale.pack(side="left")
    mkbtn(g_vol, "+", lambda: step_volume(5)).pack(side="left", padx=(4, 8))
    tv_value = mklabel(g_vol, "--")
    tv_value.configure(width=4)
    tv_value.pack(side="left")
    g_mut = grupo()
    mkbtn(g_mut, "Silenciar TV", lambda: press("mute")).pack(side="left")

    g_pc = grupo()
    mklabel(g_pc, "Som no PC").pack(side="left")
    pc_scale = mkscale(g_pc, 0, 400, 100)
    pc_scale.set(cfgd["ganho_pc"])
    pc_scale.pack(side="left", padx=(10, 6))
    pc_value = mklabel(g_pc, f"{cfgd['ganho_pc']}%")
    pc_value.configure(width=5)
    pc_value.pack(side="left")
    pc_mute_btn = mkbtn(g_pc, "Mudo", lambda: toggle_pc_mute())
    pc_mute_btn.pack(side="left", padx=(6, 0))

    g_jan = grupo()
    mkbtn(g_jan, "Definições", lambda: abrir_def()).pack(side="left", padx=(0, 6))
    mkbtn(g_jan, "Código QR", lambda: abrir_qr()).pack(side="left", padx=(0, 6))
    mkbtn(g_jan, "Outra TV", lambda: spawn("--escolher")).pack(side="left", padx=(0, 6))
    mkbtn(g_jan, "Esconder controlos", lambda: toggle_bar()).pack(side="left", padx=(0, 6))
    full_btn = mkbtn(g_jan, "Ecrã inteiro", lambda: toggle_full())
    full_btn.pack(side="left")

    g_nav = grupo()
    for text, name in (("Início", "home"), ("Voltar", "back"), ("Menu", "menu")):
        mkbtn(g_nav, text, lambda n=name: press(n)).pack(side="left", padx=(0, 6))

    g_dir = grupo()
    for text, name in (("\u25C4", "left"), ("\u25B2", "up"), ("\u25BC", "down"), ("\u25BA", "right")):
        mkbtn(g_dir, text, lambda n=name: press(n), width=3).pack(side="left", padx=(0, 4))
    mkbtn(g_dir, "OK", lambda: press("ok"), width=4).pack(side="left", padx=(2, 0))

    g_src = grupo()
    mkbtn(g_src, "Entrada", lambda: abrir_entradas()).pack(side="left", padx=(0, 6))
    mkbtn(g_src, "Canal \u2212", lambda: press("ch_down")).pack(side="left", padx=(0, 6))
    mkbtn(g_src, "Canal +", lambda: press("ch_up")).pack(side="left", padx=(0, 6))
    mkbtn(g_src, "\u23EF", lambda: press("play"), width=3).pack(side="left")

    g_acc = grupo()

    def standby():
        if messagebox.askyesno("Repouso", "Pôr a TV em repouso?\n\nNo repouso a TV desliga o Wi-Fi e só volta a "
                                          "ligar com o comando dela.\n\nPara a deixar escura e poder voltar a "
                                          "acendê-la daqui, usa \"Apagar ecrã\".", parent=root):
            press("power")

    def set_volume_direct(v):
        def work():
            try:
                adb("shell", f"cmd media_session volume --stream 3 --set {int(v)}")
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def toggle_dark():
        if not S["dark"]:
            before = S["vol"]
            if before:
                tv["vol_antes"] = before
                try:
                    update_tv(tv["nome"], vol_antes=before)
                except Exception:
                    pass
            send("BL 0")
            set_volume_direct(0)
            S["vol"] = 0
            S["dark"] = True
        else:
            send("BL 1")
            v = tv.get("vol_antes")
            if v and not S["vol"]:
                set_volume_direct(v)
                S["vol"] = v
            S["dark"] = False

    servidor_movel = {"srv": None}

    rec_btn = mkbtn(g_acc, "Gravar", lambda: toggle_rec())
    rec_btn.pack(side="left", padx=(0, 6))
    dark_btn = mkbtn(g_acc, "Apagar ecrã", toggle_dark)
    dark_btn.pack(side="left", padx=(0, 6))
    mkbtn(g_acc, "Repouso", standby).pack(side="left")

    def abrir_entradas(_e=None):
        def work():
            try:
                r = adb("shell", "am start -n com.hisilicon.tvsetting/.main.QuickSourceActivity", timeout=8)
                if b"Error" in r.stdout + r.stderr:
                    press("input")
            except Exception:
                press("input")
        threading.Thread(target=work, daemon=True).start()

    def agenda_ler():
        r = adb("shell", "cat /data/local/tmp/agenda.conf 2>/dev/null", timeout=8)
        return r.stdout.decode("utf-8", "ignore").replace("\r", "")

    def agenda_gravar(txt):
        subprocess.run([ADB, "-s", T["serial"], "shell", "cat > /data/local/tmp/agenda.conf"], input=txt.encode(),
                       capture_output=True, timeout=10, creationflags=NOWIN)

    def guardar_def(novo):
        mudou_img = any(novo[k] != cfgd[k] for k in ("res", "jpeg", "fps"))
        cfgd.update(novo)
        tv["definicoes"] = dict(cfgd)
        try:
            update_tv(tv["nome"], definicoes=dict(cfgd))
        except Exception:
            pass
        S["pc_gain"] = cfgd["ganho_pc"] / 100.0
        pc_scale.set(cfgd["ganho_pc"])
        iniciar_servidor_movel()
        if cfgd.get("ver_telemovel") and servidor_movel.get("srv"):
            abrir_qr()
        if mudou_img and V["proc"]:
            try:
                V["proc"].kill()
            except Exception:
                pass

    def novo_ouvinte_audio():
        q = queue.Queue(maxsize=50)
        with WEB["lock"]:
            WEB["ouvintes"].append(q)
        return q

    def fechar_ouvinte_audio(q):
        with WEB["lock"]:
            try:
                WEB["ouvintes"].remove(q)
            except ValueError:
                pass

    def iniciar_servidor_movel():
        srv = servidor_movel.get("srv")
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
            servidor_movel["srv"] = None
        if not cfgd.get("ver_telemovel") or not cfgd.get("senha_movel"):
            return
        acoes = {
            "up": lambda: press("up"), "down": lambda: press("down"),
            "left": lambda: press("left"), "right": lambda: press("right"),
            "ok": lambda: press("ok"), "home": lambda: press("home"),
            "back": lambda: press("back"), "menu": lambda: press("menu"),
            "mute": lambda: press("mute"), "ch_up": lambda: press("ch_up"),
            "ch_down": lambda: press("ch_down"), "play": lambda: press("play"),
            "vol_up": lambda: step_volume(5), "vol_down": lambda: step_volume(-5),
            "entrada": abrir_entradas, "apagar": toggle_dark, "repouso": standby,
        }
        Handler = criar_handler(cfgd["senha_movel"], lambda: WEB["jpeg"], acoes, AUDIO_RATE,
                                 novo_ouvinte_audio, fechar_ouvinte_audio)
        try:
            srv = ServidorMovel(("0.0.0.0", PORTA_MOVEL), Handler)
        except OSError:
            return
        servidor_movel["srv"] = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()

    def abrir_qr():
        if not (cfgd.get("ver_telemovel") and servidor_movel.get("srv")):
            messagebox.showinfo("Telemóvel", 'Liga primeiro "Ver e mexer na TV a partir do telemóvel" em '
                                              "Definições → Geral.", parent=root)
            return
        ip = ip_local()
        if not ip:
            messagebox.showinfo("Telemóvel", "Não consegui descobrir o IP deste PC na rede.", parent=root)
            return
        mostrar_qr(root, url_movel(ip, PORTA_MOVEL, cfgd["senha_movel"]))

    def abrir_def():
        ctx = {"tv": tv, "cores": (BG, PANEL, BTN, FG, DIM, ACC), "mkbtn": mkbtn, "mklabel": mklabel, "mkscale": mkscale,
               "agenda_ler": agenda_ler, "agenda_gravar": agenda_gravar, "guardar": guardar_def}
        dfn.definicoes(root, ctx)

    def rec_terminou(ficheiros, convertido):
        rec["msg"] = "gravação guardada em gravacoes" + ("" if convertido else " (AVI)")
        rec["msg_ate"] = time.time() + 8

    def toggle_rec(_e=None):
        g = rec["g"]
        if g is None:
            if not V["ok"]:
                return
            nome = tv["nome"] + time.strftime("-%Y%m%d-%H%M%S")
            tw, th = dfn.tamanho(cfgd)
            pasta = cfgd["rec_pasta"] or GRAVACOES
            rec["g"] = Gravador(pasta, nome, tw, th, REC_FPS, AUDIO_RATE, BASE, ao_terminar=rec_terminou,
                                limite_s=int(cfgd["rec_min"]) * 60)
        else:
            rec["g"] = None
            g.parar()
            rec["msg"] = "a guardar a gravação"
            rec["msg_ate"] = time.time() + 30

    def toggle_pc_mute():
        S["pc_mute"] = not S["pc_mute"]
        pc_mute_btn.configure(text="Som ligado" if S["pc_mute"] else "Mudo", fg=ACC if S["pc_mute"] else FG)

    def tv_scale_press(_e):
        S["tv_dragging"] = True

    def tv_scale_release(_e):
        S["tv_dragging"] = False
        set_tv_volume(tv_scale.get())

    def pc_scale_changed(v):
        S["pc_gain"] = int(float(v)) / 100.0
        pc_value.configure(text=f"{int(float(v))}%")

    tv_scale.bind("<ButtonPress-1>", tv_scale_press)
    tv_scale.bind("<ButtonRelease-1>", tv_scale_release)
    pc_scale.configure(command=pc_scale_changed)

    ui = {"hide_at": 0.0, "bar_shown": True, "cursor_hidden": False}

    def show_overlay_bar():
        bar.place(relx=0, rely=1.0, relwidth=1.0, anchor="sw")
        bar.lift()
        ui["bar_shown"] = True

    def hide_overlay_bar():
        bar.place_forget()
        ui["bar_shown"] = False

    show_btn = mkbtn(root, "Mostrar controlos", lambda: toggle_bar())

    def toggle_bar(_e=None):
        if S["full"]:
            return
        if ui.get("bar_off"):
            ui["bar_off"] = False
            show_btn.place_forget()
            bar.pack(side="bottom", fill="x", before=video)
        else:
            ui["bar_off"] = True
            bar.pack_forget()
            show_btn.place(relx=1.0, rely=1.0, x=-10, y=-10, anchor="se")
            show_btn.lift()

    def toggle_full(_e=None):
        if not S["full"] and ui.get("bar_off"):
            toggle_bar()
        S["full"] = not S["full"]
        root.attributes("-fullscreen", S["full"])
        if S["full"]:
            bar.pack_forget()
            hide_overlay_bar()
            full_btn.configure(text="Sair do ecrã inteiro")
            ui["hide_at"] = time.time() + 2.5
        else:
            bar.place_forget()
            bar.pack(side="bottom", fill="x", before=video)
            ui["bar_shown"] = True
            full_btn.configure(text="Ecrã inteiro")
            video.configure(cursor="")
            ui["cursor_hidden"] = False

    def on_motion(ev):
        if not S["full"]:
            return
        ui["hide_at"] = time.time() + 2.5
        if ui["cursor_hidden"]:
            video.configure(cursor="")
            ui["cursor_hidden"] = False
        y = ev.y_root - root.winfo_rooty()
        if y > root.winfo_height() - 150 and not ui["bar_shown"]:
            show_overlay_bar()

    def full_housekeeping():
        if not S["full"]:
            return
        if time.time() > ui["hide_at"]:
            px, py = root.winfo_pointerxy()
            over_bar = ui["bar_shown"] and bar.winfo_rootx() <= px <= bar.winfo_rootx() + bar.winfo_width() and \
                bar.winfo_rooty() <= py <= bar.winfo_rooty() + bar.winfo_height()
            if ui["bar_shown"] and not over_bar:
                hide_overlay_bar()
            if not ui["cursor_hidden"] and not over_bar:
                video.configure(cursor="none")
                ui["cursor_hidden"] = True

    def on_video_resize(ev):
        S["vw"], S["vh"] = ev.width, ev.height

    st = {"count": 0, "t0": time.time(), "fps": 0.0, "photo": None, "img": None, "geom": None, "shown_ms": -1,
          "shown_epoch": -1, "dark_label": None, "rec_label": None}

    def pick_frame():
        now = time.time() * 1000
        with plock:
            if not ready:
                return None
            off = min(lat) if lat else 0
            while ready:
                ep, ms, shown, img, geom = ready[0]
                if ep != V["epoch"] or (ep == st["shown_epoch"] and ms <= st["shown_ms"]):
                    ready.popleft()
                    continue
                break
            while len(ready) > 3:
                ready.popleft()
            if ready and (ready[0][1] + off + pace["ms"] <= now or len(ready) > 2):
                return ready.popleft()
            return None

    def tick():
        g = rec["g"]
        if g is not None and g.parar_ev.is_set():
            rec["g"] = None
            rec["msg"] = "a guardar a gravação (duração atingida)"
            rec["msg_ate"] = time.time() + 30
        f = pick_frame()
        if f is not None:
            ep, ms, shown, img, geom = f
            st["shown_epoch"], st["shown_ms"] = ep, ms
            st["img"] = img
            st["photo"] = ImageTk.PhotoImage(shown)
            st["geom"] = geom
            video.configure(image=st["photo"])
            st["count"] += 1
        dt = time.time() - st["t0"]
        if dt >= 1.0:
            st["fps"] = st["count"] / dt
            st["count"] = 0
            st["t0"] = time.time()
            sound = "som ao vivo" if time.time() - A["last"] < 1.5 else "sem som"
            if V["ok"]:
                hint = ""
                if V["black_since"] and time.time() - V["black_since"] > 6 and not S["dark"]:
                    hint = "   imagem preta: experimenta Início e voltar a entrar no HDMI"
                dbg = ""
                if os.environ.get("TVDEBUG"):
                    dbg = f"   [chegam {V['rx'] / dt:.1f}, folga {pace['ms']} ms]"
                V["rx"] = 0
                extra = ""
                if rec["g"] is not None:
                    extra = "   a gravar"
                elif rec["msg"] and time.time() < rec["msg_ate"]:
                    extra = "   " + rec["msg"]
                root.title(f"{tv['nome']}   {st['fps']:.1f} imagens/s   {sound}{extra}{hint}{dbg}")
                status.place_forget()
            else:
                root.title(f"{tv['nome']}   {V['msg']}")
                status.configure(text=V["msg"])
                status.place(x=14, y=10)
        if S["vol"] is not None and not S["tv_dragging"]:
            if tv_scale.get() != S["vol"]:
                tv_scale.set(S["vol"])
            tv_value.configure(text=str(S["vol"]))
        g = rec["g"]
        rec_want = f"Parar {g.segundos() // 60:02d}:{g.segundos() % 60:02d}" if g else "Gravar"
        if st["rec_label"] != rec_want:
            rec_btn.configure(text=rec_want, fg=ACC if g else FG)
            st["rec_label"] = rec_want
        want = "Acender ecrã" if S["dark"] else "Apagar ecrã"
        if st["dark_label"] != want:
            dark_btn.configure(text=want, fg=ACC if S["dark"] else FG)
            st["dark_label"] = want
        full_housekeeping()
        root.after(8, tick)

    def to_tv(ev):
        g = st["geom"]
        if not g:
            return None
        w, h = S["vw"], S["vh"]
        _, _, dw, dh = g
        ox, oy = (w - dw) / 2, (h - dh) / 2
        x, y = ev.x - ox, ev.y - oy
        if x < 0 or y < 0 or x >= dw or y >= dh:
            return None
        return int(x / dw * TV_W), int(y / dh * TV_H)

    def on_click(ev):
        p = to_tv(ev)
        if p:
            send(f"T {p[0]} {p[1]}")

    def on_wheel(ev):
        up = ev.delta > 0
        press("vol_up" if up else "vol_down", 2)
        if S["vol"] is not None:
            S["vol"] = max(0, min(100, S["vol"] + (2 if up else -2)))

    def save(_e=None):
        if st["img"] is None:
            return
        os.makedirs(PRINTS, exist_ok=True)
        name = os.path.join(PRINTS, time.strftime("tv-%Y%m%d-%H%M%S.png"))
        st["img"].save(name)
        root.title(f"{tv['nome']}   guardado: " + os.path.basename(name))

    def close(_e=None):
        V["stop"] = True
        srv = servidor_movel.get("srv")
        if srv is not None:
            try:
                srv.shutdown()
            except Exception:
                pass
        g = rec["g"]
        if g is not None:
            rec["g"] = None
            g.parar(converter=False)
            g.fechado.wait(6)
        for p in (V["proc"], A["proc"]):
            if p:
                try:
                    p.kill()
                except Exception:
                    pass
        if holder["player"]:
            holder["player"].close()
        if C["port"] and T["serial"]:
            try:
                subprocess.Popen([ADB, "-s", T["serial"], "forward", "--remove", f"tcp:{C['port']}"], creationflags=NOWIN)
            except Exception:
                pass
        try:
            guard.close()
        except Exception:
            pass
        root.destroy()

    def on_escape(_e=None):
        if S["full"]:
            toggle_full()
        else:
            close()

    video.bind("<Configure>", on_video_resize)
    video.bind("<Button-1>", on_click)
    video.bind("<Button-3>", lambda e: press("back"))
    root.bind("<MouseWheel>", on_wheel)
    root.bind("<Motion>", on_motion)
    for key, name in (("<Up>", "up"), ("<Down>", "down"), ("<Left>", "left"), ("<Right>", "right"),
                      ("<Return>", "ok"), ("<BackSpace>", "back"), ("<Home>", "home")):
        root.bind(key, lambda e, n=name: press(n))
    root.bind("<plus>", lambda e: step_volume(5))
    root.bind("<equal>", lambda e: step_volume(5))
    root.bind("<Prior>", lambda e: step_volume(5))
    root.bind("<minus>", lambda e: step_volume(-5))
    root.bind("<Next>", lambda e: step_volume(-5))
    root.bind("<m>", lambda e: press("mute"))
    root.bind("<r>", toggle_rec)
    root.bind("<R>", toggle_rec)
    root.bind("<s>", save)
    root.bind("<S>", save)
    root.bind("<F11>", toggle_full)
    root.bind("<c>", toggle_bar)
    root.bind("<e>", abrir_entradas)
    root.bind("<E>", abrir_entradas)
    root.bind("<C>", toggle_bar)
    root.bind("<f>", toggle_full)
    root.bind("<F>", toggle_full)
    root.bind("<Escape>", on_escape)
    root.protocol("WM_DELETE_WINDOW", close)
    root.focus_set()
    tick()
    iniciar_servidor_movel()
    if cfgd["inteiro"]:
        root.after(700, toggle_full)
    root.mainloop()


def main():
    args = sys.argv[1:]
    tvs = load_tvs()
    if args and args[0] == "--escolher":
        chooser()
        return
    if args:
        for tv in tvs:
            if tv["nome"].lower() == args[0].lower():
                if tv.get("tipo") == "telemovel":
                    erro = launch_phone(tv)
                    if erro:
                        r = tk.Tk()
                        r.withdraw()
                        messagebox.showinfo("Telemóvel", erro)
                        r.destroy()
                    return
                viewer(tv)
                return
        chooser()
        return
    if len(tvs) == 1 and tvs[0].get("tipo") != "telemovel":
        viewer(tvs[0])
    else:
        chooser()


if __name__ == "__main__":
    main()
