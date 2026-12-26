# -*- coding: utf-8 -*-
"""Leitura do PDF com o PDFium, o mesmo motor do Chrome. Não depende da tela.

O PDFium não aceita duas chamadas ao mesmo tempo, por isso tudo passa pela TRAVA. Página e texto são
fechados logo depois do uso: só fica na memória o que está à vista.
"""
import ctypes
import os
import re
import tempfile
import threading
import unicodedata
from array import array
from collections import OrderedDict
from datetime import datetime

import pypdfium2 as pdfium
import pypdfium2.raw as c

TRAVA = threading.RLock()
LIMITE_PIXELS = 24000000            # página ampliada além disso é desenhada menor e esticada
HIFEN = "\x02"                      # é assim que o PDFium marca o hífen de quebra de linha


class ErroPDF(Exception):
    pass


class PrecisaSenha(ErroPDF):
    pass


class Pagina:
    """Texto, posição de cada letra e links. As medidas partem do canto de cima da página, em pontos."""

    def __init__(self, texto, caixas, links):
        self.texto, self.caixas, self.links = texto, caixas, links

    def caixa(self, i):
        return self.caixas[4 * i:4 * i + 4]

    def letra_em(self, x, y):
        """Posição entre letras mais próxima do ponto, para a seleção."""
        melhor, menor = 0, None
        for i in range(len(self.texto)):
            e, t, d, b = self.caixa(i)
            if d <= e and b <= t:
                continue
            fora_y = max(t - y, 0, y - b)
            fora_x = max(e - x, 0, x - d)
            # A linha certa pesa mais do que a distância na horizontal.
            dist = fora_y * 1000 + fora_x
            if menor is None or dist < menor:
                menor, melhor = dist, i + (x > (e + d) / 2)
        return melhor

    def sobre_texto(self, x, y):
        return any(e <= x <= d and t <= y <= b for e, t, d, b in
                   (self.caixa(i) for i in range(len(self.texto))))

    def palavra(self, i):
        t = self.texto
        i = min(i, len(t) - 1)
        if i < 0:
            return 0, 0
        if not t[i].isalnum() and i and t[i - 1].isalnum():
            i -= 1
        # Ponto, traço e barra no meio ficam juntos: número de processo, CPF e data saem inteiros.
        def dentro(k):
            return t[k].isalnum() or (t[k] in ".-/" and 0 < k < len(t) - 1 and t[k - 1].isalnum()
                                      and t[k + 1].isalnum())
        a = b = i
        while a > 0 and dentro(a - 1):
            a -= 1
        while b < len(t) and dentro(b):
            b += 1
        return a, max(b, i + 1)

    def linha(self, i):
        t = self.texto
        a = max(t.rfind("\n", 0, i), t.rfind("\r", 0, i)) + 1
        fins = [k for k in (t.find("\r", i), t.find("\n", i)) if k >= 0]
        return a, min(fins) if fins else len(t)

    def faixas(self, ini, fim):
        """Retângulos que cobrem as letras de ini a fim, um por trecho de linha."""
        saida = []
        for i in range(max(0, ini), min(fim, len(self.texto))):
            e, t, d, b = self.caixa(i)
            if d <= e or b <= t:
                continue
            if saida:
                u = saida[-1]
                comum = min(b, u[3]) - max(t, u[1])
                if comum > 0.5 * min(b - t, u[3] - u[1]) and -2 < e - u[2] < 3 * (b - t):
                    u[1], u[2], u[3] = min(u[1], t), max(u[2], d), max(u[3], b)
                    continue
            saida.append([e, t, d, b])
        return saida


def limpar(texto):
    """Texto pronto para a área de transferência."""
    saida, i, n = [], 0, len(texto)
    while i < n:
        x = texto[i]
        if x == HIFEN:
            j = i + 1
            while j < n and texto[j] in "\r\n":
                j += 1
            # Palavra partida no fim da linha volta a ser uma só. Número mantém o traço.
            if not (i and texto[i - 1].isalpha() and j < n and texto[j].isalpha()):
                saida.append("-")
            i = j if j > i + 1 else i + 1
            continue
        saida.append(x)
        i += 1
    t = "".join(saida).replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")
    return t.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


_dobras = {}


def _dobrar(x):
    r = _dobras.get(x)
    if r is None:
        r = "".join(k for k in unicodedata.normalize("NFKD", x.casefold()) if not unicodedata.combining(k))
        _dobras[x] = r
    return r


def achatar(texto):
    """Minúsculas, sem acento e com espaços simples. O mapa leva cada letra à posição original."""
    saida, mapa, i, n = [], array("I"), 0, len(texto)
    espaco = True
    while i < n:
        x = texto[i]
        if x == HIFEN:
            j = i + 1
            while j < n and texto[j] in "\r\n":
                j += 1
            if not (i and texto[i - 1].isalpha() and j < n and texto[j].isalpha()):
                saida.append("-")
                mapa.append(i)
            i, espaco = j, False
            continue
        if x.isspace() or x == "\0":
            if not espaco:
                saida.append(" ")
                mapa.append(i)
            espaco = True
        else:
            for k in _dobrar(x):
                saida.append(k)
                mapa.append(i)
                espaco = False
        i += 1
    return "".join(saida), mapa


def procurar(texto, termo):
    """Trechos (início, fim) em que o termo aparece, sem ligar para acento, maiúscula ou quebra de linha."""
    alvo = achatar(termo)[0].strip()
    if not alvo:
        return []
    plano, mapa = achatar(texto)
    saida, i = [], plano.find(alvo)
    while i >= 0:
        saida.append((mapa[i], mapa[i + len(alvo) - 1] + 1))
        i = plano.find(alvo, i + len(alvo))
    return saida


class Leitor:
    def __init__(self, caminho, senha=None):
        self.caminho = str(caminho)
        self.senha = senha          # só na memória, para poder assinar um PDF protegido
        self._textos = {}
        self._paginas = OrderedDict()
        with TRAVA:
            try:
                self.pdf = pdfium.PdfDocument(self.caminho, password=senha or None)
            except pdfium.PdfiumError as e:
                if e.err_code == c.FPDF_ERR_PASSWORD:
                    raise PrecisaSenha("Este PDF pede senha.") from e
                raise ErroPDF("Não consegui abrir. O arquivo está danificado ou não é um PDF.") from e
            except OSError as e:
                raise ErroPDF("Não encontrei o arquivo ou não tenho acesso a ele.") from e
            try:
                # Sem isto não aparecem os campos preenchidos nem o selo das assinaturas.
                self.pdf.init_forms()
            except pdfium.PdfiumError:
                pass
            self.tamanhos = []
            for i in range(len(self.pdf)):
                try:
                    l, a = self.pdf.get_page_size(i)
                except pdfium.PdfiumError:
                    l = a = 0
                self.tamanhos.append((l, a) if l > 0 and a > 0 else (595.0, 842.0))
        if not self.tamanhos:
            self.fechar()
            raise ErroPDF("Este PDF não tem nenhuma página.")

    def __len__(self):
        return len(self.tamanhos)

    def fechar(self):
        with TRAVA:
            if self.pdf:
                self.pdf.close()
                self.pdf = None

    def pintar(self, n, escala, giro=0):
        """Devolve (bytes BGRx, largura, altura, passo) ou None se a página não puder ser desenhada."""
        l, a = self.tamanhos[n]
        escala = min(escala, (LIMITE_PIXELS / (l * a)) ** 0.5)
        with TRAVA:
            if not self.pdf:
                return None
            try:
                pagina = self.pdf[n]
            except pdfium.PdfiumError:
                return None
            try:
                b = pagina.render(scale=escala, rotation=90 * giro, force_bitmap_format=c.FPDFBitmap_BGRx)
                try:
                    return ctypes.string_at(b.buffer, b.stride * b.height), b.width, b.height, b.stride
                finally:
                    b.close()
            except (pdfium.PdfiumError, MemoryError):
                return None
            finally:
                pagina.close()

    def salvar_pagina(self, n, destino):
        """Grava só esta página em outro PDF, com o texto e a qualidade originais."""
        destino = os.path.abspath(destino)
        if os.path.normcase(os.path.realpath(destino)) == os.path.normcase(os.path.realpath(self.caminho)):
            raise ErroPDF("Escolha outro nome. O original nunca é alterado.")
        tmp = None
        try:
            d, tmp = tempfile.mkstemp(suffix=".tmp", prefix="justipdf_", dir=os.path.dirname(destino))
            os.close(d)
            with TRAVA:
                novo = pdfium.PdfDocument.new()
                try:
                    novo.import_pages(self.pdf, [n])
                    pagina = novo[0]
                    try:
                        # Carimbo de assinatura e campo preenchido sumiriam sem o formulário de origem.
                        # Nesse caso eles viram parte do desenho da página.
                        if self._tem_campo(pagina):
                            c.FPDFPage_Flatten(pagina, c.FLAT_NORMALDISPLAY)
                    finally:
                        pagina.close()
                    novo.save(tmp)
                finally:
                    novo.close()
            os.replace(tmp, destino)
            tmp = None
        except pdfium.PdfiumError as e:
            raise ErroPDF("Não consegui separar esta página.") from e
        except OSError as e:
            raise ErroPDF("Não consegui gravar o arquivo. Ele está aberto em outro programa?") from e
        finally:
            if tmp:
                os.remove(tmp)

    @staticmethod
    def _tem_campo(pagina):
        for i in range(c.FPDFPage_GetAnnotCount(pagina)):
            a = c.FPDFPage_GetAnnot(pagina, i)
            tipo = c.FPDFAnnot_GetSubtype(a)
            c.FPDFPage_CloseAnnot(a)
            if tipo == c.FPDF_ANNOT_WIDGET:
                return True
        return False

    def texto(self, n):
        """Só o texto, que é o que a busca precisa."""
        t = self._textos.get(n)
        return t if t is not None else self._ler(n, False)

    def na_memoria(self, n):
        return self._paginas.get(n)

    def pagina(self, n):
        return self._paginas.get(n) or self._ler(n, True)

    def _ler(self, n, completa):
        with TRAVA:
            vazia = Pagina("", array("f"), [])
            if not self.pdf:
                return vazia if completa else ""
            if completa and n in self._paginas:
                return self._paginas[n]
            try:
                pagina = self.pdf[n]
            except pdfium.PdfiumError:
                return vazia if completa else ""
            try:
                tp = pagina.get_textpage()
                try:
                    total = max(0, c.FPDFText_CountChars(tp))
                    letras = []
                    for i in range(total):
                        u = c.FPDFText_GetUnicode(tp, i)
                        letras.append(HIFEN if u == 0xFFFE else chr(u) if 0 < u < 0x110000 else "\0")
                    texto = self._textos[n] = "".join(letras)
                    if not completa:
                        return texto
                    virar = self._conversor(pagina, n)
                    caixas, r = array("f"), c.FS_RECTF()
                    for i in range(total):
                        if texto[i] in "\r\n" or not c.FPDFText_GetLooseCharBox(tp, i, r):
                            caixas.extend((0, 0, 0, 0))
                        else:
                            caixas.extend(virar(r.left, r.bottom, r.right, r.top))
                finally:
                    tp.close()
                p = Pagina(texto, caixas, self._links(pagina, virar))
            except pdfium.PdfiumError:
                return vazia if completa else ""
            finally:
                pagina.close()
            self._paginas[n] = p
            while len(self._paginas) > 24:
                self._paginas.popitem(last=False)
            return p

    def _conversor(self, pagina, n):
        """Da medida interna do PDF, que parte do pé da folha, para a da tela, já com o giro da página."""
        l, a = self.tamanhos[n]
        fino = 100                  # o PDFium devolve inteiros, o aumento evita arredondar
        x, y = ctypes.c_int(), ctypes.c_int()

        def ponto(px, py):
            c.FPDF_PageToDevice(pagina, 0, 0, round(l * fino), round(a * fino), 0, px, py, x, y)
            return x.value / fino, y.value / fino
        o, h, v = ponto(0, 0), ponto(1000, 0), ponto(0, 1000)
        ax, ay = (h[0] - o[0]) / 1000, (h[1] - o[1]) / 1000
        bx, by = (v[0] - o[0]) / 1000, (v[1] - o[1]) / 1000

        def virar(x0, y0, x1, y1):
            p, q = o[0] + ax * x0 + bx * y0, o[1] + ay * x0 + by * y0
            r, s = o[0] + ax * x1 + bx * y1, o[1] + ay * x1 + by * y1
            return min(p, r), min(q, s), max(p, r), max(q, s)
        return virar

    def para_o_pdf(self, n, area):
        """Da medida da tela para a interna do PDF. Devolve (x0, y0, x1, y1) e o giro próprio da página."""
        l, a = self.tamanhos[n]
        x, y, fino = ctypes.c_double(), ctypes.c_double(), 100
        with TRAVA:
            pagina = self.pdf[n]
            try:
                p = []
                for px, py in (area[:2], area[2:]):
                    c.FPDF_DeviceToPage(pagina, 0, 0, round(l * fino), round(a * fino), 0, round(px * fino),
                                        round(py * fino), x, y)
                    p.append((x.value, y.value))
                giro = c.FPDFPage_GetRotation(pagina)
            finally:
                pagina.close()
        (x0, y0), (x1, y1) = p
        return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), giro

    def _links(self, pagina, virar):
        """[(retângulo, número da página ou endereço)]"""
        saida, pos, link, r = [], ctypes.c_int(0), c.FPDF_LINK(), c.FS_RECTF()
        while c.FPDFLink_Enumerate(pagina, pos, link):
            if not c.FPDFLink_GetAnnotRect(link, r):
                continue
            destino = c.FPDFLink_GetDest(self.pdf, link)
            alvo = None
            if destino:
                alvo = c.FPDFDest_GetDestPageIndex(self.pdf, destino)
                alvo = alvo if alvo >= 0 else None
            else:
                acao = c.FPDFLink_GetAction(link)
                if acao and c.FPDFAction_GetType(acao) == c.PDFACTION_URI:
                    tam = c.FPDFAction_GetURIPath(self.pdf, acao, None, 0)
                    b = ctypes.create_string_buffer(tam)
                    c.FPDFAction_GetURIPath(self.pdf, acao, b, tam)
                    alvo = b.value.decode("utf-8", "replace") or None
            if alvo is not None:
                saida.append((virar(r.left, r.bottom, r.right, r.top), alvo))
        return saida

    def resumo(self):
        """Dados do arquivo para a tela Recentes."""
        with TRAVA:
            m = self.pdf.get_metadata_dict(skip_empty=True)
            assinaturas = max(0, c.FPDF_GetSignatureCount(self.pdf))
        criado = None
        try:
            data = re.match(r"D:(\d{14})", m.get("CreationDate", ""))
            criado = datetime.strptime(data.group(1), "%Y%m%d%H%M%S").timestamp() if data else None
        except (ValueError, OverflowError, OSError):
            pass
        return {"titulo": m.get("Title", "").strip(), "autor": m.get("Author", "").strip(), "criado": criado,
                "assinaturas": assinaturas}

    def marcadores(self):
        """[(nível, título, página ou None)]"""
        saida = []
        with TRAVA:
            for m in self.pdf.get_toc():
                d = m.get_dest()
                titulo = " ".join(m.get_title().replace("\0", "").split())
                saida.append((m.level, titulo or "Sem título", d.get_index() if d else None))
        return saida
