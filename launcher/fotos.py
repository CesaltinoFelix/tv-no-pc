import argparse
import os
import shutil
import subprocess
import sys
from multiprocessing import Pool

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

LARGURA, ALTURA = 1280, 720
PACOTE = "casa.inicio.tv"
EXT = (".jpg", ".jpeg", ".png")


def preparar(args):
    origem, destino = args
    try:
        im = Image.open(origem)
        im.draft("RGB", (LARGURA * 2, ALTURA * 2))
        im = ImageOps.exif_transpose(im).convert("RGB")
        fundo = ImageOps.fit(im, (LARGURA // 4, ALTURA // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(10))
        fundo = fundo.resize((LARGURA, ALTURA), Image.BICUBIC)
        fundo = ImageEnhance.Brightness(fundo).enhance(0.55)
        frente = ImageOps.contain(im, (LARGURA, ALTURA), Image.LANCZOS)
        fundo.paste(frente, ((LARGURA - frente.width) // 2, (ALTURA - frente.height) // 2))
        fundo.save(destino, "JPEG", quality=86, optimize=True)
        return True
    except Exception as e:
        print("falhou", origem, e)
        return False


def achar_adb():
    for c in (os.environ.get("ADB"), shutil.which("adb"), r"C:\scrcpy\adb.exe"):
        if c and os.path.exists(c):
            return c
    return "adb"


def main():
    ap = argparse.ArgumentParser(description="Prepara as fotos para o ecrã inicial da TV e envia-as.")
    ap.add_argument("pasta", help="pasta com as fotos originais")
    ap.add_argument("--serial", help="endereço da TV no adb, por exemplo 192.168.1.31:5555")
    ap.add_argument("--so-preparar", action="store_true", help="só gerar as fotos, sem enviar")
    a = ap.parse_args()

    aqui = os.path.dirname(os.path.abspath(__file__))
    saida = os.path.join(aqui, "fotos")
    shutil.rmtree(saida, ignore_errors=True)
    os.makedirs(saida)
    fontes = sorted(os.path.join(r, f) for r, _, fs in os.walk(a.pasta) for f in fs if f.lower().endswith(EXT))
    if not fontes:
        sys.exit("Não encontrei fotos nessa pasta.")
    trabalhos = [(f, os.path.join(saida, f"{i:04d}.jpg")) for i, f in enumerate(fontes, 1)]
    with Pool(max(1, (os.cpu_count() or 2) - 1)) as p:
        ok = sum(p.map(preparar, trabalhos, chunksize=4))
    print(f"{ok} de {len(fontes)} fotos prontas em {saida}")
    if a.so_preparar:
        return

    adb = [achar_adb()] + (["-s", a.serial] if a.serial else [])
    destino = f"/sdcard/Android/data/{PACOTE}/files/fotos"
    subprocess.run(adb + ["shell", f"rm -rf {destino}; mkdir -p {destino}"], check=True)
    subprocess.run(adb + ["push", saida + "/.", destino + "/"], check=True)
    print("fotos enviadas para a TV")


if __name__ == "__main__":
    main()
