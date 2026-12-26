# -*- coding: utf-8 -*-
"""python testes/test_atualizador.py            busca, download e conferência, contra um servidor local
python testes/test_atualizador.py troca PACOTE ALVO    troca de verdade um programa instalado"""
import hashlib
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import atualizador as at  # noqa: E402

DADOS = b"pacote de teste" * 50000
falhas = 0


def ok(nome, certo):
    global falhas
    falhas += not certo
    print("ok   " if certo else "FALHA", nome, flush=True)


def busca():
    paginas = {}

    class S(BaseHTTPRequestHandler):
        def do_GET(self):
            d = paginas.get(self.path)
            self.send_response(200 if d is not None else 404)
            self.end_headers()
            self.wfile.write(d or b"")

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), S)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    raiz = "http://127.0.0.1:%d" % srv.server_port
    at.URL, nome = raiz + "/ultima", at.nome_pacote()

    def publicar(etiqueta, sha=hashlib.sha256(DADOS).hexdigest(), nomes=(nome, "SHA256SUMS.txt")):
        paginas.update({"/ultima": json.dumps({"tag_name": etiqueta, "body": "Novidades", "assets": [
            {"name": n, "size": len(DADOS), "browser_download_url": "%s/%s" % (raiz, n)} for n in nomes]}).encode(),
            "/" + nome: DADOS, "/SHA256SUMS.txt": ("%s  %s\n" % (sha, nome)).encode()})

    def erra(f, pedaco):
        try:
            f()
        except at.ErroAtualizacao as e:
            return pedaco in str(e)
        return False
    ok("sem versão publicada", erra(at.buscar, "Ainda não há"))
    publicar("v%s-d%d" % (at.VERSAO, at.DIST))
    ok("mesma versão não oferece", at.buscar() is None)
    publicar("v0.9-d99")
    ok("versão antiga não oferece", at.buscar() is None)
    publicar("v%s-d99" % at.VERSAO)
    n = at.buscar()
    ok("dist maior oferece", n and n["versao"] == at.VERSAO + " dist 99" and n["nome"] == nome)
    ok("0.100 é maior que 0.86", at.tupla("v0.100-d1") > at.tupla("v0.86-d99") > at.tupla("0.86"))
    andou = []
    p = at.baixar(n, lambda a, b: andou.append((a, b)) or True)
    ok("baixa e confere", p.read_bytes() == DADOS and andou[-1] == (len(DADOS), len(DADOS)))
    ok("cancelar para", erra(lambda: at.baixar(n, lambda *a: False), ""))
    ok("arquivo trocado é recusado", erra(lambda: at.baixar(dict(n, sha="0" * 64)), "não confere"))
    publicar("v%s-d99" % at.VERSAO, sha="")
    ok("sem soma é recusado", erra(at.buscar, "soma de verificação"))
    publicar("v%s-d99" % at.VERSAO, nomes=("SHA256SUMS.txt",))
    ok("sem pacote deste sistema avisa", erra(at.buscar, "sem pacote"))
    srv.shutdown()
    at.URL = raiz + "/ultima"
    srv.server_close()
    ok("sem internet avisa", erra(at.buscar, "internet"))
    ok("pacote de cada sistema", [at.nome_pacote(*x) for x in (("win32", "AMD64"), ("linux", "x86_64"), ("darwin", "arm64"),
       ("darwin", "x86_64"))] == ["JustiPDF-Windows-Setup.exe", "JustiPDF-Linux-x86_64.tar.gz",
                                  "JustiPDF-Mac-arm64.dmg", "JustiPDF-Mac-x86_64.dmg"])


def troca(pacote, alvo):
    """Um programa de mentira segura a pasta por 4 s. A troca tem que esperar, tirar o arquivo velho e deixar tudo certo."""
    import shutil
    import tempfile
    pacote, alvo = Path(pacote).resolve(), Path(alvo).resolve()
    copia = Path(tempfile.mkdtemp()) / pacote.name
    shutil.copy(pacote, copia)
    dentro = alvo / ("Contents/Resources" if sys.platform == "darwin" else "_internal")
    velho = dentro / "arquivo_da_versao_velha.txt"
    velho.write_text("x")
    aberto = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])
    threading.Thread(target=aberto.wait, daemon=True).start()       # sem isto o processo vira zumbi no Linux e no Mac
    p = at.aplicar(copia, alvo, aberto.pid, abrir=False)
    time.sleep(2)
    ok("espera o programa fechar", velho.exists() and aberto.poll() is None)
    ok("terminou sem erro", p.wait(timeout=240) == 0)
    for _ in range(60):                                             # o instalador do Windows segue num segundo processo
        if not velho.exists():
            break
        time.sleep(1)
    ok("trocou a pasta", not velho.exists() and dentro.exists())
    ok("não deixou sobras", not [x for x in alvo.parent.iterdir() if x.name.startswith(alvo.name + ".")])


if __name__ == "__main__":
    troca(*sys.argv[2:4]) if sys.argv[1:2] == ["troca"] else busca()
    sys.exit(1 if falhas else 0)
