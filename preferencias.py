# -*- coding: utf-8 -*-
"""Preferências do usuário: tema, painel e arquivos recentes, em .justipdf/config.json."""
import json
import os
import time
from pathlib import Path

ARQUIVO = Path.home() / ".justipdf" / "config.json"
MAXIMO = 200


def ler():
    try:
        d = json.loads(ARQUIVO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def mudar(**valores):
    """Relê antes de gravar, porque pode haver outra janela aberta."""
    d = {**ler(), **valores}
    try:
        ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
        tmp = ARQUIVO.with_suffix(".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, ARQUIVO)
    except OSError:
        pass                                        # preferência perdida não pode atrapalhar a leitura


def recentes():
    return [x for x in ler().get("recentes", []) if isinstance(x, dict) and x.get("arquivo")]


def _igual(a, b):
    return os.path.normcase(a) == os.path.normcase(b)


def onde_parou(caminho):
    """O que se sabe deste arquivo: página em que parou, quando foi aberto, se está fixado."""
    return next((x for x in recentes() if _igual(x["arquivo"], str(caminho))), {})


def lembrar(caminho):
    """Põe o arquivo no começo dos recentes, mantendo a página em que parou e o alfinete."""
    c = str(Path(caminho).absolute())
    lista = [{**onde_parou(c), "arquivo": c, "quando": time.time()}] + [
        x for x in recentes() if not _igual(x["arquivo"], c)]
    mudar(recentes=[x for n, x in enumerate(lista) if n < MAXIMO or x.get("fixado")])


def anotar(caminho, **leitura):
    """Guarda onde a leitura parou, sem mexer na ordem."""
    mudar(recentes=[{**x, **leitura} if _igual(x["arquivo"], str(caminho)) else x for x in recentes()])


def fixar(caminho):
    """Fixa ou solta."""
    mudar(recentes=[{**x, "fixado": not x.get("fixado")} if _igual(x["arquivo"], caminho) else x for x in recentes()])


def esquecer(caminho=None):
    """Tira um arquivo da lista ou, sem caminho, todos os que não estão fixados."""
    mudar(recentes=[x for x in recentes() if (not _igual(x["arquivo"], caminho) if caminho else x.get("fixado"))])
