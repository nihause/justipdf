# -*- coding: utf-8 -*-
"""Monta o pacote do sistema em que roda, na pasta pacotes/:  python ferramentas/empacotar.py

  Windows  JustiPDF-Windows-Setup.exe   (precisa do Inno Setup 6)
  Linux    JustiPDF-Linux-x86_64.tar.gz
  Mac      JustiPDF-Mac-arm64.dmg ou JustiPDF-Mac-x86_64.dmg

Precisa de: pip install -r requirements.txt pyinstaller pillow
"""
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
import atualizador  # noqa: E402
import versao  # noqa: E402

SAIDA, TRABALHO = RAIZ / "pacotes", RAIZ / "montagem"
NUMERO = "%s.%d" % (versao.VERSAO, versao.DIST)
LINUX = sys.platform.startswith("linux")


def rodar(*cmd):
    subprocess.run([str(x) for x in cmd], check=True, cwd=RAIZ)


def programa():
    dados = [("icones", "icones"), ("cadeia", "cadeia"), ("LICENCAS.txt", ".")]
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
           "--name", "justipdf" if LINUX else "JustiPDF", "--distpath", TRABALHO / "dist",
           "--workpath", TRABALHO / "obra", "--specpath", TRABALHO, "--exclude-module", "tkinter",
           "--icon", RAIZ / "icones" / ("justipdf.ico" if os.name == "nt" else "justipdf.png")]
    for origem, destino in dados:
        cmd += ["--add-data", "%s%s%s" % (RAIZ / origem, os.pathsep, destino)]
    # O PDFium vem numa biblioteca solta, e o acesso ao token é um módulo compilado: o PyInstaller não acha tudo sozinho.
    for m in ("pypdfium2", "pypdfium2_raw") + (() if os.name == "nt" else ("pkcs11",)):
        cmd += ["--collect-all", m]
    if sys.platform == "darwin":
        cmd += ["--osx-bundle-identifier", "br.com.rodsoft.justipdf"]
    rodar(*cmd, RAIZ / "justipdf.py")
    if LINUX:       # o programa do token traz bibliotecas próprias, que precisam destas duas na versão do computador
        for nome in ("libstdc++.so.6", "libgcc_s.so.1"):
            (TRABALHO / "dist" / "justipdf" / "_internal" / nome).unlink(missing_ok=True)


def iscc():
    achado = shutil.which("iscc")
    for base in ("ProgramFiles(x86)", "ProgramFiles"):
        c = Path(os.environ.get(base, "")) / "Inno Setup 6" / "ISCC.exe"
        achado = achado or (str(c) if c.is_file() else None)
    if not achado:
        raise SystemExit("Falta o Inno Setup 6.")
    return achado


def windows():
    rodar(iscc(), "/Qp", "/DVersao=" + versao.NOME_VERSAO, "/DNumero=" + NUMERO, "/DOrigem=%s" % (TRABALHO / "dist" / "JustiPDF"),
          "/DSaida=%s" % SAIDA, RAIZ / "instalador" / "justipdf.iss")


def linux(destino):
    with tarfile.open(destino, "w:gz") as t:
        t.add(TRABALHO / "dist" / "justipdf", "justipdf")


def mac(destino):
    app = TRABALHO / "dist" / "JustiPDF.app"
    info = app / "Contents" / "Info.plist"
    d = plistlib.loads(info.read_bytes())
    d.update(CFBundleShortVersionString=NUMERO, CFBundleVersion=NUMERO, NSHighResolutionCapable=True,
             CFBundleDevelopmentRegion="pt_BR", CFBundleDocumentTypes=[{
                 "CFBundleTypeName": "Documento PDF", "CFBundleTypeRole": "Viewer", "LSHandlerRank": "Alternate",
                 "LSItemContentTypes": ["com.adobe.pdf"]}])
    info.write_bytes(plistlib.dumps(d))
    rodar("codesign", "--force", "--deep", "--sign", "-", app)
    rodar("codesign", "--verify", "--deep", app)
    disco = TRABALHO / "disco"
    disco.mkdir()
    rodar("ditto", app, disco / "JustiPDF.app")
    os.symlink("/Applications", disco / "Applications")
    rodar("hdiutil", "create", "-volname", "JustiPDF", "-srcfolder", disco, "-ov", "-format", "UDZO", destino)


if __name__ == "__main__":
    shutil.rmtree(TRABALHO, ignore_errors=True)
    SAIDA.mkdir(exist_ok=True)
    programa()
    pacote = SAIDA / atualizador.nome_pacote()
    windows() if os.name == "nt" else (mac if sys.platform == "darwin" else linux)(pacote)
    print("%s  %.1f MB" % (pacote, pacote.stat().st_size / 1e6))
