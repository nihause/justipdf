# -*- coding: utf-8 -*-
"""Atualização pelas versões publicadas no GitHub (Releases).

buscar() > baixar(), que confere o SHA-256 > aplicar(), que troca o programa depois que ele fecha e o abre de novo.
Preferências e recentes ficam em .justipdf, na pasta do usuário, e não são tocados.
"""
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from versao import DIST, REPOSITORIO, VERSAO

URL = "https://api.github.com/repos/%s/releases/latest" % REPOSITORIO
PAGINA = "https://rodsoft.com.br/produto/justipdf"
CONGELADO = bool(getattr(sys, "frozen", False))


class ErroAtualizacao(Exception):
    """Mensagem já em português, para mostrar ao usuário."""


def tupla(etiqueta):
    """v0.86-d2 -> (0, 86, 0, 2)"""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?(?:-d(\d+))?", etiqueta.strip())
    return tuple(int(x or 0) for x in m.groups()) if m else ()


ATUAL = tupla("%s-d%d" % (VERSAO, DIST))


def nome_pacote(sistema=None, maquina=None):
    sistema = sistema or sys.platform
    maquina = (maquina or platform.machine()).lower()
    arm = maquina in ("arm64", "aarch64")
    if sistema.startswith("win"):
        return "JustiPDF-Windows-Setup.exe"
    if sistema == "darwin":
        return "JustiPDF-Mac-%s.dmg" % ("arm64" if arm else "x86_64")
    return "JustiPDF-Linux-%s.tar.gz" % ("arm64" if arm else "x86_64")


def pasta():
    """A pasta do programa (Windows e Linux) ou o JustiPDF.app (Mac)."""
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        return next((p for p in exe.parents if p.suffix == ".app"), exe.parent)
    return exe.parent


def _abrir(url, espera):
    ped = urllib.request.Request(url, headers={"User-Agent": "JustiPDF", "Accept": "*/*"})
    try:
        return urllib.request.urlopen(ped, timeout=espera)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ErroAtualizacao("Ainda não há versão publicada para baixar.")
        raise ErroAtualizacao("O servidor de atualizações respondeu com o erro %d. Tente mais tarde." % e.code)
    except OSError:
        raise ErroAtualizacao("Não consegui falar com o servidor de atualizações. Confira a internet.")


def buscar():
    """Dicionário da versão nova, ou None se já está na última."""
    with _abrir(URL, 15) as r:
        try:
            d = json.loads(r.read())
        except ValueError:
            raise ErroAtualizacao("Resposta inválida do servidor de atualizações.")
    nova = tupla(str(d.get("tag_name", "")))
    if not nova or nova <= ATUAL:
        return None
    nome = nome_pacote()
    ativos = {a.get("name"): a for a in d.get("assets", [])}
    if nome not in ativos or "SHA256SUMS.txt" not in ativos:
        raise ErroAtualizacao("Há versão nova, mas ainda sem pacote para este computador. Tente mais tarde.")
    with _abrir(ativos["SHA256SUMS.txt"]["browser_download_url"], 15) as r:
        somas = dict(reversed(x.split(None, 1)) for x in r.read().decode("utf-8").splitlines() if len(x.split(None, 1)) == 2)
    sha = somas.get(nome, "").lower()
    if not re.fullmatch("[0-9a-f]{64}", sha):
        raise ErroAtualizacao("A versão nova não traz a soma de verificação. Por segurança, não vou instalar.")
    return {"versao": "%d.%d" % nova[:2] + (".%d" % nova[2] if nova[2] else "") + (" dist %d" % nova[3] if nova[3] else ""),
            "notas": str(d.get("body") or "").strip(), "nome": nome, "sha": sha,
            "url": ativos[nome]["browser_download_url"], "tamanho": int(ativos[nome].get("size") or 0)}


def baixar(nova, andou=lambda feito, total: True):
    """Baixa e confere. andou() devolve False para desistir."""
    lugar = Path(tempfile.mkdtemp(prefix="justipdf-"))
    destino, soma, feito = lugar / nova["nome"], hashlib.sha256(), 0
    try:
        with _abrir(nova["url"], 30) as r, open(destino, "wb") as f:
            while bloco := r.read(1 << 18):
                f.write(bloco)
                soma.update(bloco)
                feito += len(bloco)
                if not andou(feito, nova["tamanho"]):
                    raise ErroAtualizacao("")
        if soma.hexdigest() != nova["sha"]:
            raise ErroAtualizacao("O arquivo baixado não confere com o publicado. Nada foi instalado.")
        return destino
    except ErroAtualizacao:
        shutil.rmtree(lugar, ignore_errors=True)
        raise
    except OSError:
        shutil.rmtree(lugar, ignore_errors=True)
        raise ErroAtualizacao("O download foi interrompido. Tente de novo.")


# Espera o programa fechar, troca a pasta inteira e, se a troca falhar, devolve a anterior.
_TROCA = r'''#!/bin/sh
pid="$1"; pacote="$2"; alvo="$3"; abrir="$4"; temp="$(dirname "$pacote")"
registro="$HOME/.justipdf/atualizacao.log"
mkdir -p "$HOME/.justipdf"; exec >"$registro" 2>&1
n=0; while kill -0 "$pid" 2>/dev/null && [ $n -lt 120 ]; do sleep 1; n=$((n+1)); done
if kill -0 "$pid" 2>/dev/null; then echo "O programa nao fechou."; exit 1; fi
novo="$alvo.novo"; velho="$alvo.antigo"; rm -rf "$novo"
case "$pacote" in
  *.dmg) monte="$temp/disco"; mkdir -p "$monte"
         hdiutil attach -nobrowse -readonly -mountpoint "$monte" "$pacote" && ditto "$monte/JustiPDF.app" "$novo"; certo=$?
         hdiutil detach "$monte" ;;
  *) mkdir -p "$novo" && tar -xzf "$pacote" -C "$novo" --strip-components=1; certo=$? ;;
esac
if [ $certo -eq 0 ]; then
  rm -rf "$velho"
  if mv "$alvo" "$velho"; then
    if mv "$novo" "$alvo"; then rm -rf "$velho"; echo "Atualizado."; else mv "$velho" "$alvo"; echo "Voltei a versao anterior."; fi
  fi
else echo "Falha ao abrir o pacote."; rm -rf "$novo"; fi
rm -rf "$temp"
[ "$abrir" = nao ] && exit 0
case "$alvo" in *.app) open "$alvo" ;; *) exec "$alvo/justipdf" >/dev/null 2>&1 ;; esac
'''


def aplicar(pacote, alvo=None, pid=None, abrir=True):
    """Deixa a troca rodando à parte. Quem chama deve fechar o programa em seguida."""
    pacote, alvo, pid = Path(pacote), Path(alvo or pasta()), pid or os.getpid()
    # As variáveis internas do empacotador não podem passar para a versão nova.
    amb = {k: v for k, v in os.environ.items() if not k.startswith("_PYI_")}
    if pacote.suffix == ".exe":
        return subprocess.Popen(
            [str(pacote), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=%s" % alvo, "/ESPERAR=%d" % pid]
            + ([] if abrir else ["/NAOABRIR=1"]), close_fds=True, env=amb, creationflags=subprocess.DETACHED_PROCESS)
    if not os.access(alvo.parent, os.W_OK) or not os.access(alvo, os.W_OK):
        raise ErroAtualizacao("Não tenho permissão para trocar o programa em %s. Baixe a versão nova em %s." % (alvo, PAGINA))
    roteiro = pacote.with_name("trocar.sh")
    roteiro.write_text(_TROCA, encoding="utf-8")
    return subprocess.Popen(["/bin/sh", str(roteiro), str(pid), str(pacote), str(alvo), "sim" if abrir else "nao"],
                            stdin=subprocess.DEVNULL, env=amb, start_new_session=True)
