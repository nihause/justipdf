# -*- coding: utf-8 -*-
"""Rodar na pasta do programa:  python -m unittest discover testes      (precisa também do pypdf)"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QFont, QFontDatabase, QImage, QPageSize, QPainter, QPdfWriter
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link

import impressao
import justipdf
import leitor
import preferencias
import recentes

app = QApplication.instance() or QApplication([])
# Sem tela, o Qt não acha sozinho as fontes do sistema.
FONTES = ["C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
          "/System/Library/Fonts/Supplemental/Arial.ttf"]
FONTE = next(QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(f))[0]
             for f in FONTES if os.path.exists(f))
pasta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
P = Path(pasta.name)
preferencias.ARQUIVO = P / "config.json"
FRASE = "Indenização por dano moral"


def gerar(nome, paginas=5):
    w = QPdfWriter(str(P / "base.pdf"))
    w.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    w.setResolution(72)
    p = QPainter(w)
    p.setFont(QFont(FONTE, 14))
    for n in range(paginas):
        if n:
            w.newPage()
        p.drawText(60, 80, FRASE)
        p.drawText(60, 110, "Autos 0001234-56.2025.8.16.0130 folha %d" % (n + 1))
    p.end()
    s = PdfWriter(clone_from=PdfReader(P / "base.pdf"))
    s.pages[1].rotate(90)
    pai = s.add_outline_item("Petição inicial", 0)
    s.add_outline_item("Procuração", 2, parent=pai)
    s.add_annotation(0, Link(rect=(50, 50, 150, 80), target_page_index=3))
    s.add_annotation(0, Link(rect=(200, 50, 300, 80), url="https://www.tjpr.jus.br"))
    s.write(P / nome)
    return P / nome


ARQ = gerar("ação nº 1.pdf")


def esperar(cond, seg=10):
    fim = time.time() + seg
    while not cond() and time.time() < fim:
        QTest.qWait(10)
    return cond()


class Motor(unittest.TestCase):
    def setUp(self):
        self.d = leitor.Leitor(ARQ)
        self.addCleanup(self.d.fechar)

    def test_abre_caminho_com_acento(self):
        self.assertEqual(len(self.d), 5)
        self.assertIn(FRASE, self.d.texto(0))

    def test_marcadores(self):
        self.assertEqual(self.d.marcadores(), [(0, "Petição inicial", 0), (1, "Procuração", 2)])

    def test_links(self):
        self.assertEqual([a for _, a in self.d.pagina(0).links], [3, "https://www.tjpr.jus.br"])
        r = self.d.pagina(0).links[0][0]
        alt = self.d.tamanhos[0][1]
        for a, b in zip(r, (50, alt - 80, 150, alt - 50)):
            self.assertAlmostEqual(a, b, delta=0.5)

    def test_realce_cai_sobre_a_tinta(self):
        """Normal e com a página virada, em todos os giros da folha."""
        for n in (0, 1):
            pg = self.d.pagina(n)
            a, b = leitor.procurar(pg.texto, FRASE)[0]
            e, t, d, f = self._junta(pg, a, b)
            r = self.d.pintar(n, 1)
            img = QImage(*r, QImage.Format.Format_RGB32)
            tinta = [(x, y) for y in range(img.height()) for x in range(img.width())
                     if img.pixelColor(x, y).lightness() < 128]
            dentro = [1 for x, y in tinta if e - 1 <= x <= d + 1 and t - 1 <= y <= f + 1]
            self.assertGreater(len(dentro), len(tinta) * 0.25)
            self.assertLess(len(dentro), len(tinta) * 0.6)

    @staticmethod
    def _junta(pg, a, b):
        c = [pg.caixa(i) for i in range(a, b)]
        return min(x[0] for x in c), min(x[1] for x in c), max(x[2] for x in c), max(x[3] for x in c)

    def test_busca(self):
        self.assertEqual(len(leitor.procurar("Indenização, INDENIZACAO e indeni\x02\r\nzação", "indenizacao")), 3)
        self.assertEqual(leitor.procurar("dano\r\nmoral", "dano moral"), [(0, 11)])
        self.assertEqual(len(leitor.procurar("0001234\x02\r\n56", "0001234-56")), 1)
        self.assertEqual(leitor.procurar("abc", " "), [])

    def test_limpar(self):
        self.assertEqual(leitor.limpar("indeni\x02\r\nzação"), "indenização")
        self.assertEqual(leitor.limpar("1234\x02\r\n56"), "1234-56")

    def test_palavra_pega_o_numero_do_processo(self):
        pg = self.d.pagina(0)
        a, b = pg.palavra(pg.texto.index("56.2025"))
        self.assertEqual(pg.texto[a:b], "0001234-56.2025.8.16.0130")

    def test_salvar_uma_pagina(self):
        self.d.salvar_pagina(2, P / "so.pdf")
        n = leitor.Leitor(P / "so.pdf")
        self.assertEqual((len(n), n.texto(0)), (1, self.d.texto(2)))
        self.assertEqual(n.pintar(0, 1), self.d.pintar(2, 1))
        n.fechar()
        self.d.salvar_pagina(1, P / "so.pdf")               # página virada continua virada
        n = leitor.Leitor(P / "so.pdf")
        self.assertEqual((n.tamanhos[0], n.pintar(0, 1)), (self.d.tamanhos[1], self.d.pintar(1, 1)))
        n.fechar()
        with self.assertRaises(leitor.ErroPDF):
            self.d.salvar_pagina(0, ARQ)

    def test_senha_e_arquivo_ruim(self):
        w = PdfWriter(clone_from=PdfReader(ARQ))
        w.encrypt("segredo", algorithm="RC4-128")
        w.write(P / "s.pdf")
        for senha in (None, "errada"):
            with self.assertRaises(leitor.PrecisaSenha):
                leitor.Leitor(P / "s.pdf", senha)
        leitor.Leitor(P / "s.pdf", "segredo").fechar()
        (P / "ruim.pdf").write_text("não sou pdf", encoding="utf-8")
        with self.assertRaises(leitor.ErroPDF):
            leitor.Leitor(P / "ruim.pdf")
        with self.assertRaises(leitor.ErroPDF):
            leitor.Leitor(P / "nao_existe.pdf")


class Tela(unittest.TestCase):
    def setUp(self):
        preferencias.mudar(recentes=[])
        self.j = justipdf.Janela()
        self.j.show()
        self.assertTrue(self.j.abrir(ARQ))
        self.v = self.j.visor
        self.assertTrue(esperar(lambda: self.v.cache and self.v.doc.na_memoria(0)))
        self.addCleanup(self.j.close)

    def ponto(self, n, termo, fim=False):
        pg = self.v.doc.pagina(n)
        a, b = leitor.procurar(pg.texto, termo)[0]
        e, t, d, f = pg.caixa(b - 1 if fim else a)
        q = self.v._transformar(n).map(QPointF(d - 0.3 if fim else e + 0.3, (t + f) / 2))
        return QPoint(round(q.x()), round(q.y()))

    def test_selecionar_e_copiar_em_todos_os_giros(self):
        vp = self.v.viewport()
        for _ in range(4):
            self.v.ir(0)
            self.v.ajustar("inteira")
            QTest.mousePress(vp, Qt.MouseButton.LeftButton, pos=self.ponto(0, FRASE))
            QTest.mouseMove(vp, self.ponto(0, FRASE, True))
            QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=self.ponto(0, FRASE, True))
            self.assertEqual(self.v.texto_selecionado(), FRASE)
            self.j.girar()

    def test_busca_navega(self):
        self.j.campo_busca.setText("indenizacao")
        self.j.buscar()
        self.assertTrue(esperar(lambda: not self.v.buscando))
        self.assertEqual((len(self.v.achados), self.v.foco), (5, 0))
        self.v.outro_achado(-1)
        self.assertEqual(self.v.foco, 4)
        self.assertIn(4, self.v.visiveis())
        self.assertEqual(self.j.contagem.text(), "5 de 5")

    def test_zoom_segura_o_ponto(self):
        p = QPointF(self.ponto(0, "0130"))
        n, x, y = self.v._no_papel(p)
        self.v.por_zoom(3, p)
        m, x2, y2 = self.v._no_papel(p)
        self.assertEqual(n, m)
        self.assertAlmostEqual(x, x2, delta=1)
        self.assertAlmostEqual(y, y2, delta=1)

    def test_volta_onde_parou(self):
        self.v.por_zoom(1.5)
        self.v.ir(3)
        self.j.fechar(0)
        self.assertIsNone(self.j.visor)
        self.j.abrir(ARQ)
        self.assertEqual((self.j.visor.pagina, self.j.visor.zoom), (3, 1.1))      # página lembrada, zoom sempre 110%

    def test_nao_repete_aba(self):
        self.j.abrir(str(ARQ))
        self.assertEqual(self.j.abas.count(), 1)

    def test_link_interno(self):
        self.v.ajustar("inteira")
        e, t, d, f = self.v.doc.pagina(0).links[0][0]
        q = self.v._transformar(0).map(QPointF((e + d) / 2, (t + f) / 2)).toPoint()
        QTest.mouseClick(self.v.viewport(), Qt.MouseButton.LeftButton, pos=q)
        self.assertEqual(self.v.pagina, 3)

    def test_guia_recentes(self):
        self.v.ir(2)
        self.v.por_zoom(2)
        self.j.fechar(0)
        self.assertEqual(self.j.faixa.atual(), "Recentes")          # sem documento, ela aparece sozinha
        r = self.j.recentes
        self.assertEqual(r.atual, str(ARQ))
        d = recentes.informacoes(str(ARQ), 2)
        self.assertEqual((d["processo"], d["paginas"], d["pagina"]), ("0001234-56.2025.8.16.0130", 5, 2))
        self.assertFalse(d["imagem"].isNull())
        self.assertIn("erro", recentes.informacoes(str(P / "nada.pdf")))
        r._fixar(str(ARQ))
        preferencias.esquecer()                                     # limpar poupa o fixado
        self.assertEqual([x["pagina"] for x in preferencias.recentes()], [2])
        r.filtro.setText("nao existe")
        self.assertIsNone(r.atual)
        r.filtro.clear()
        r.b_abrir.click()
        self.assertEqual((self.j.faixa.atual(), self.j.visor.pagina, self.j.visor.zoom), ("Início", 2, 1.1))

    def test_atalho_sai_dos_recentes(self):
        self.j.a_recentes.trigger()
        self.assertIs(self.j.pilha.currentWidget(), self.j.recentes)
        self.j.a_depois.trigger()
        self.assertIs(self.j.pilha.currentWidget(), self.j.abas)
        self.assertEqual(self.v.pagina, 1)

    def test_chave_de_tema(self):
        for nome in ("escuro", "claro"):
            self.j.tema.click()
            self.assertEqual(preferencias.ler()["tema"], nome)
            self.assertEqual(justipdf.visual.ESCURO, nome == "escuro")

    def test_impressao(self):
        i = QPrinter()
        i.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        i.setOutputFileName(str(P / "impresso.pdf"))
        i.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        impressao.enviar(self.v.doc, 0, i, range(1, 4))
        d = leitor.Leitor(P / "impresso.pdf")
        self.assertEqual(len(d), 3)
        d.fechar()


if __name__ == "__main__":
    unittest.main()
