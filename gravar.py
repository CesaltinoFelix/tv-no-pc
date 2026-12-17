import os
import shutil
import struct
import subprocess
import threading
import time

LIMITE = 1_700_000_000
NOWIN = 0x08000000


def achar_ffmpeg(base):
    for c in (shutil.which("ffmpeg"), os.path.join(base, "tools", "ffmpeg", "bin", "ffmpeg.exe")):
        if c and os.path.exists(c):
            return c
    return None


def _chunk(tag, data):
    pad = b"\0" if len(data) % 2 else b""
    return tag + struct.pack("<I", len(data)) + data + pad


class AviMjpeg:
    def __init__(self, path, largura, altura, fps, taxa, canais=2):
        self.path = path
        self.largura = largura
        self.altura = altura
        self.fps = fps
        self.taxa = taxa
        self.canais = canais
        self.f = open(path, "wb")
        self.idx = []
        self.quadros = 0
        self.bytes_audio = 0
        self.max_quadro = 0
        self._cabecalho()
        self.movi_ini = self.f.tell()
        self.f.write(b"LIST" + struct.pack("<I", 4) + b"movi")

    def _cabecalho(self):
        w, h, fps = self.largura, self.altura, self.fps
        bloco = self.canais * 2
        avih = struct.pack("<IIIIIIIIIIIIII", int(1_000_000 / fps), 0, 0, 0x10, 0, 0, 2, 1_000_000, w, h, 0, 0, 0, 0)
        strh_v = b"vids" + b"MJPG" + struct.pack("<IHHIIIIIIIIhhhh", 0, 0, 0, 0, 1, fps, 0, 0, 1_000_000, 0xFFFFFFFF, 0, 0, 0, w, h)
        strf_v = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0x47504A4D, w * h * 3, 0, 0, 0, 0)
        strh_a = b"auds" + b"\0\0\0\0" + struct.pack("<IHHIIIIIIIIhhhh", 0, 0, 0, 0, bloco, self.taxa * bloco, 0, 0, 1_000_000, 0xFFFFFFFF, bloco, 0, 0, 0, 0)
        strf_a = struct.pack("<HHIIHH", 1, self.canais, self.taxa, self.taxa * bloco, bloco, 16)
        strl_v = b"LIST" + struct.pack("<I", 4 + 8 + len(strh_v) + 8 + len(strf_v)) + b"strl" + _chunk(b"strh", strh_v) + _chunk(b"strf", strf_v)
        strl_a = b"LIST" + struct.pack("<I", 4 + 8 + len(strh_a) + 8 + len(strf_a)) + b"strl" + _chunk(b"strh", strh_a) + _chunk(b"strf", strf_a)
        hdrl = b"hdrl" + _chunk(b"avih", avih) + strl_v + strl_a
        self.f.write(b"RIFF" + struct.pack("<I", 0) + b"AVI ")
        self.f.write(b"LIST" + struct.pack("<I", len(hdrl)) + hdrl)
        self.pos_avih = 12 + 8 + 4 + 8
        self.pos_strh_v = self.pos_avih + 56 + 8 + 4 + 8
        self.pos_strh_a = self.pos_strh_v + len(strh_v) + 8 + len(strf_v) + 8 + 4 + 8

    def _escrever(self, tag, dados, chave):
        off = self.f.tell() - self.movi_ini - 8
        self.f.write(_chunk(tag, dados))
        self.idx.append((tag, 0x10 if chave else 0, off, len(dados)))

    def quadro(self, jpeg):
        self._escrever(b"00dc", jpeg, True)
        self.quadros += 1
        self.max_quadro = max(self.max_quadro, len(jpeg))

    def audio(self, pcm):
        self._escrever(b"01wb", pcm, True)
        self.bytes_audio += len(pcm)

    def tamanho(self):
        return self.f.tell()

    def fechar(self):
        fim_movi = self.f.tell()
        self.f.seek(self.movi_ini + 4)
        self.f.write(struct.pack("<I", fim_movi - self.movi_ini - 8))
        self.f.seek(fim_movi)
        idx = b"".join(t + struct.pack("<III", fl, off, n) for t, fl, off, n in self.idx)
        self.f.write(_chunk(b"idx1", idx))
        total = self.f.tell()
        self.f.seek(4)
        self.f.write(struct.pack("<I", total - 8))
        self.f.seek(self.pos_avih + 16)
        self.f.write(struct.pack("<I", self.quadros))
        self.f.seek(self.pos_avih + 28)
        self.f.write(struct.pack("<I", self.max_quadro + self.canais * self.taxa * 2))
        self.f.seek(self.pos_strh_v + 32)
        self.f.write(struct.pack("<I", self.quadros))
        self.f.seek(self.pos_strh_a + 32)
        self.f.write(struct.pack("<I", self.bytes_audio // (self.canais * 2)))
        self.f.close()


class Gravador:
    def __init__(self, pasta, nome, largura, altura, fps, taxa, base, ao_terminar=None, limite_s=0):
        os.makedirs(pasta, exist_ok=True)
        self.pasta = pasta
        self.nome = nome
        self.largura = largura
        self.altura = altura
        self.fps = fps
        self.taxa = taxa
        self.base = base
        self.ao_terminar = ao_terminar
        self.limite_s = limite_s
        self.lock = threading.Lock()
        self.ultimo = None
        self.novo = False
        self.parar_ev = threading.Event()
        self.converter = True
        self.fechado = threading.Event()
        self.t0 = None
        self.parte = 0
        self.ficheiros = []
        self.w = None
        self.audio_total = 0
        self.inicio = time.time()
        self.thread = threading.Thread(target=self._correr, daemon=True)
        self.thread.start()

    def _abrir(self):
        self.parte += 1
        sufixo = "" if self.parte == 1 else f"-parte{self.parte}"
        path = os.path.join(self.pasta, f"{self.nome}{sufixo}.avi")
        self.w = AviMjpeg(path, self.largura, self.altura, self.fps, self.taxa)
        self.ficheiros.append(path)
        self.t0 = time.time()
        self.audio_total = 0

    def quadro(self, jpeg):
        with self.lock:
            self.ultimo = jpeg
            self.novo = True

    def audio(self, pcm):
        with self.lock:
            if self.w is None:
                return
            self.w.audio(pcm)
            self.audio_total += len(pcm)

    def segundos(self):
        return int(time.time() - self.inicio)

    def _correr(self):
        passo = 1.0 / self.fps
        n = 0
        proximo = time.time()
        while not self.parar_ev.is_set():
            agora = time.time()
            if self.limite_s and agora - self.inicio >= self.limite_s:
                self.parar_ev.set()
                break
            if agora < proximo:
                time.sleep(min(0.01, proximo - agora))
                continue
            proximo += passo
            with self.lock:
                jpeg = self.ultimo
                if jpeg is None:
                    proximo = time.time() + passo
                    continue
                if self.w is None:
                    self._abrir()
                    n = 0
                    proximo = time.time() + passo
                esperado = int((time.time() - self.t0) * self.taxa) * 4
                falta = esperado - self.audio_total
                if falta > self.taxa * 4 // 4:
                    falta -= falta % 4
                    self.w.audio(bytes(falta))
                    self.audio_total += falta
                self.w.quadro(jpeg)
                n += 1
                if self.w.tamanho() > LIMITE:
                    self.w.fechar()
                    self.w = None
        with self.lock:
            if self.w is not None:
                self.w.fechar()
                self.w = None
        self.fechado.set()
        self._converter()

    def parar(self, converter=True):
        self.converter = converter
        self.parar_ev.set()

    def _converter(self):
        ff = achar_ffmpeg(self.base) if self.converter else None
        resultado = []
        for avi in self.ficheiros:
            if not os.path.exists(avi):
                continue
            if not ff:
                resultado.append(avi)
                continue
            mp4 = avi[:-4] + ".mp4"
            try:
                r = subprocess.run([ff, "-y", "-loglevel", "error", "-i", avi, "-c:v", "libx264", "-preset", "veryfast",
                                    "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", mp4],
                                   capture_output=True, creationflags=NOWIN)
                if r.returncode == 0 and os.path.exists(mp4) and os.path.getsize(mp4) > 1000:
                    os.remove(avi)
                    resultado.append(mp4)
                else:
                    resultado.append(avi)
            except Exception:
                resultado.append(avi)
        if self.ao_terminar:
            self.ao_terminar(resultado, ff is not None)
