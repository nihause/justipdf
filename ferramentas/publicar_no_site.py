# -*- coding: utf-8 -*-
"""Copia a última versão publicada no GitHub para a pasta de downloads de um site.

    python ferramentas/publicar_no_site.py PASTA        por exemplo ...\\download\\items\\justipdf

Baixa os quatro pacotes e o instalar.sh, confere o SHA-256 e só então troca os arquivos da pasta.
"""
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import atualizador  # noqa: E402

ONDE = {"JustiPDF-Windows-Setup.exe": "windows", "JustiPDF-Linux-x86_64.tar.gz": "linux",
        "JustiPDF-Mac-arm64.dmg": "mac", "JustiPDF-Mac-x86_64.dmg": "mac"}
TITULOS = {"JustiPDF-Windows-Setup.exe": ("JustiPDF para Windows", "Avançar, Avançar, Concluir. Windows 10 ou 11, 64 bits."),
           "JustiPDF-Linux-x86_64.tar.gz": ("JustiPDF para Linux", "Pacote avulso, Intel ou AMD de 64 bits."),
           "JustiPDF-Mac-arm64.dmg": ("JustiPDF para Mac com chip Apple", "M1 ou mais novo."),
           "JustiPDF-Mac-x86_64.dmg": ("JustiPDF para Mac com Intel", "Modelos anteriores a 2021.")}
COMANDO = "`curl -fsSL https://rodsoft.com.br/instalar/justipdf | sh`"
PASSOS = {"windows": ["Baixe e abra o instalador. Se o Windows avisar que o editor é desconhecido, clique em `Mais informações` e em "
                      "`Executar assim mesmo`.", "Clique em Avançar, Avançar e Concluir. Daqui em diante ele se atualiza sozinho."],
          "linux": ["Abra o terminal, cole " + COMANDO + " e aperte Enter. Ele baixa e instala sozinho.",
                    "Abra o JustiPDF pelo menu de aplicativos."],
          "mac": ["Abra o Terminal, cole " + COMANDO + " e aperte Enter. Ele escolhe entre chip Apple e Intel.",
                  "Pelo arquivo: abra, arraste para Aplicativos e, na primeira vez, libere em Ajustes do Sistema, Privacidade e Segurança."]}


def baixar(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "JustiPDF"}), timeout=120) as r:
        return r.read()


def main(pasta):
    d = json.loads(baixar(atualizador.URL))
    urls = {a["name"]: a["browser_download_url"] for a in d["assets"]}
    nomes = [*ONDE, "instalar.sh", "SHA256SUMS.txt"]
    with ThreadPoolExecutor(4) as grupo:
        dados = dict(zip(nomes, grupo.map(lambda n: baixar(urls[n]), nomes)))
    somas = dict(reversed(x.split(None, 1)) for x in dados["SHA256SUMS.txt"].decode().splitlines())
    for n in ONDE:
        if hashlib.sha256(dados[n]).hexdigest() != somas[n]:
            raise SystemExit("Não confere: %s. Nada foi trocado." % n)
    v = atualizador.tupla(d["tag_name"])
    versao = "%d.%d dist %d" % (v[0], v[1], v[3])
    data = d["published_at"][:10]

    def gravar(destino, conteudo):
        destino.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=destino.parent)
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
        os.replace(tmp, destino)
    pasta = Path(pasta)
    for n, dir_ in ONDE.items():
        gravar(pasta / dir_ / n, dados[n])
        gravar(pasta / dir_ / (n + ".info.json"), json.dumps({"sha256": somas[n], "data": data, "tamanho": len(dados[n])}).encode())
    gravar(pasta / "instalar.sh", dados["instalar.sh"])
    sistemas = {s: {"arquivos": {n: {"ordem": k + 1, "titulo": TITULOS[n][0], "descricao": TITULOS[n][1]}
                                 for k, n in enumerate(x for x in ONDE if ONDE[x] == s)}, "passos": PASSOS[s]} for s in PASSOS}
    gravar(pasta / "programa.json", json.dumps({
        "nome": "JustiPDF", "descricao": "Leitor de PDF leve, com assinatura digital por token. Depois de instalado, avisa quando "
        "há versão nova e atualiza com a sua confirmação.", "versao": versao, "repositorio": atualizador.REPOSITORIO,
        "sistemas": sistemas}, ensure_ascii=False, indent=2).encode("utf-8"))
    print("Publicado:", versao)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(sys.argv[1])
