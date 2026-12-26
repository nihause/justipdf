# -*- coding: utf-8 -*-
"""Área de leitura: rolagem contínua, zoom, seleção de texto, links e busca.

Só as páginas à vista, e as vizinhas, são desenhadas, sempre fora da linha principal, para a tela não travar.
"""
import threading
import time
from bisect import bisect_right
from collections import OrderedDict

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QTransform
from PySide6.QtWidgets import QAbstractScrollArea, QMenu

import leitor
import visual

PONTO = 96 / 72                     # pixels por ponto em 100%
VAO = 12
ZOOM_MIN, ZOOM_MAX = 0.1, 6.0
ZOOM_INICIAL = 1.1                  # todo arquivo abre em 110%
MEMORIA = 96 * 1024 * 1024          # páginas prontas guardadas por documento


class Pintor(QObject):
    """Desenha as páginas em segundo plano. Um pedido novo substitui o anterior do mesmo tipo."""
    pronta = Signal(object, object)         # chave, imagem (None se a página falhou)
    ORDEM = ("pagina", "texto", "mini")

    def __init__(self, doc):
        super().__init__()
        self.doc = doc
        self.filas = {t: [] for t in self.ORDEM}
        self.sinal = threading.Condition()
        self.atual, self.vivo = None, True
        self.linha = threading.Thread(target=self._rodar, daemon=True)
        self.linha.start()

    def pedir(self, tipo, chaves):
        """Chave: (tipo, página, escala, giro)."""
        with self.sinal:
            self.filas[tipo] = [k for k in chaves if k != self.atual]
            self.sinal.notify()

    def _rodar(self):
        while True:
            with self.sinal:
                self.atual = None
                while self.vivo and not any(self.filas.values()):
                    self.sinal.wait()
                if not self.vivo:
                    return
                fila = next(self.filas[t] for t in self.ORDEM if self.filas[t])
                k = self.atual = fila.pop(0)
            img = None
            if k[0] == "texto":
                self.doc.pagina(k[1])
            else:
                r = self.doc.pintar(k[1], k[2], k[3])
                if r:
                    img = QImage(r[0], r[1], r[2], r[3], QImage.Format.Format_RGB32).copy()
            if self.vivo:
                self.pronta.emit(k, img)

    def parar(self):
        with self.sinal:
            self.vivo = False
            self.sinal.notify()
        self.linha.join()


class Procura(QObject):
    """Busca em segundo plano, página por página."""
    achou = Signal(int, int, object)        # rodada, página, trechos
    acabou = Signal(int)

    def __init__(self, doc):
        super().__init__()
        self.doc, self.rodada, self.linha = doc, 0, None

    def comecar(self, termo):
        self.parar()
        self.linha = threading.Thread(target=self._rodar, args=(self.rodada, termo), daemon=True)
        self.linha.start()

    def _rodar(self, rodada, termo):
        for n in range(len(self.doc)):
            if rodada != self.rodada:
                return
            trechos = leitor.procurar(self.doc.texto(n), termo)
            if trechos and rodada == self.rodada:
                self.achou.emit(rodada, n, trechos)
            time.sleep(0.0005)              # deixa o desenho das páginas passar na frente
        if rodada == self.rodada:
            self.acabou.emit(rodada)

    def parar(self):
        self.rodada += 1
        if self.linha:
            self.linha.join()
            self.linha = None


class Visor(QAbstractScrollArea):
    mudou_pagina = Signal(int)
    mudou_zoom = Signal()
    mudou_busca = Signal()
    abrir_link = Signal(str)
    marcou = Signal(int, object)            # página e retângulo escolhidos para a assinatura
    desistiu = Signal()
    salvar_pagina = Signal(int)

    def __init__(self, doc):
        super().__init__()
        self.doc = doc
        self.zoom, self.ajuste, self.giro = ZOOM_INICIAL, None, 0      # ajuste: largura, inteira ou None
        self.topos, self.larg_total, self.alt_total = [], 0, 0
        self.cache, self.peso, self.falhas = OrderedDict(), 0, set()
        self._pagina = 0
        self.ancora = self.ponta = None     # (página, posição entre letras)
        self.apertado = None
        self.mao = None
        self.marcando, self.canto = False, None     # modo de desenhar o lugar da assinatura
        self.termo, self.achados, self.por_pagina, self.foco, self.buscando = "", [], {}, -1, False
        self.pintor = Pintor(doc)
        self.pintor.pronta.connect(self._chegou)
        self.procura = Procura(doc)
        self.procura.achou.connect(self._achou)
        self.procura.acabou.connect(self._acabou)
        self.espera = QTimer(self, singleShot=True, interval=25)
        self.espera.timeout.connect(self._pedir)
        self.arrasto = QTimer(self, interval=40)
        self.arrasto.timeout.connect(self._rolar_arrastando)
        self.setFrameShape(QAbstractScrollArea.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.viewport().setMouseTracking(True)
        self.verticalScrollBar().setSingleStep(60)
        self.horizontalScrollBar().setSingleStep(40)
        self._arrumar()

    # ---- medidas
    @property
    def escala(self):
        return self.zoom * PONTO

    def tamanho(self, n):
        l, a = self.doc.tamanhos[n]
        return (a, l) if self.giro % 2 else (l, a)

    def _calcular_ajuste(self):
        if not self.ajuste:
            return
        vl, va = self.viewport().width() - 2 * VAO, self.viewport().height() - 2 * VAO
        l, a = self.tamanho(self._pagina)
        if self.ajuste == "largura":
            l = max(self.tamanho(n)[0] for n in range(len(self.doc))) if len(self.doc) < 50 else l
            z = vl / (l * PONTO)
        else:
            z = min(vl / (l * PONTO), va / (a * PONTO))
        self.zoom = min(ZOOM_MAX, max(ZOOM_MIN, z))

    def _arrumar(self):
        """Refaz a posição das páginas e o alcance da rolagem."""
        self._calcular_ajuste()
        e, y, larg = self.escala, VAO, 0
        self.topos = []
        for n in range(len(self.doc)):
            l, a = self.tamanho(n)
            self.topos.append(y)
            y += round(a * e) + VAO
            larg = max(larg, round(l * e))
        self.larg_total, self.alt_total = larg + 2 * VAO, y
        vp = self.viewport()
        self.verticalScrollBar().setRange(0, max(0, y - vp.height()))
        self.verticalScrollBar().setPageStep(max(1, vp.height() - 40))
        self.horizontalScrollBar().setRange(0, max(0, self.larg_total - vp.width()))
        self.horizontalScrollBar().setPageStep(max(1, vp.width()))
        self.espera.start()
        vp.update()

    def retangulo(self, n):
        """Lugar da página na tela, já descontada a rolagem."""
        l, a = self.tamanho(n)
        l, a = round(l * self.escala), round(a * self.escala)
        x = max(0, (max(self.larg_total, self.viewport().width()) - l) // 2) - self.horizontalScrollBar().value()
        return QRectF(x, self.topos[n] - self.verticalScrollBar().value(), l, a)

    def _transformar(self, n):
        """Dos pontos da página para a tela."""
        l, a = self.doc.tamanhos[n]
        t = (QTransform(), QTransform(0, 1, -1, 0, a, 0), QTransform(-1, 0, 0, -1, l, a),
             QTransform(0, -1, 1, 0, 0, l))[self.giro]
        r = self.retangulo(n)
        return t * QTransform.fromScale(self.escala, self.escala) * QTransform.fromTranslate(r.x(), r.y())

    def pagina_em(self, y):
        return max(0, bisect_right(self.topos, y + self.verticalScrollBar().value()) - 1)

    def visiveis(self):
        return range(self.pagina_em(0), self.pagina_em(self.viewport().height()) + 1)

    @property
    def pagina(self):
        return self._pagina

    # ---- navegação
    def ir(self, n, y=0.0):
        """Vai à página. y é a fração da altura dela."""
        n = max(0, min(n, len(self.doc) - 1))
        self.verticalScrollBar().setValue(
            round(self.topos[n] - VAO / 2 + y * self.tamanho(n)[1] * self.escala))
        self._marcar(n)

    def _marcar(self, n):
        if n != self._pagina:
            self._pagina = n
            self.mudou_pagina.emit(n)

    def scrollContentsBy(self, dx, dy):
        fim = self.verticalScrollBar()
        no_fim = fim.maximum() > 0 and fim.value() == fim.maximum()
        self._marcar(len(self.doc) - 1 if no_fim else self.pagina_em(self.viewport().height() / 3))
        self.espera.start()
        self.viewport().update()

    def ajustar(self, modo):
        n, y = self._onde()
        self.ajuste = modo
        self._arrumar()
        self.ir(n, 0 if modo == "inteira" else y)
        self.mudou_zoom.emit()

    def por_zoom(self, z, ponto=None):
        """Amplia mantendo parado o ponto debaixo do cursor."""
        z = min(ZOOM_MAX, max(ZOOM_MIN, z))
        p = ponto or QPointF(self.viewport().width() / 2, self.viewport().height() / 3)
        n = self.pagina_em(p.y())
        r = self.retangulo(n)
        fx, fy = (p.x() - r.x()) / r.width(), (p.y() - r.y()) / r.height()
        self.zoom, self.ajuste = z, None
        self._arrumar()
        r = self.retangulo(n)
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        h.setValue(round(h.value() + r.x() + fx * r.width() - p.x()))
        v.setValue(round(v.value() + r.y() + fy * r.height() - p.y()))
        self.mudou_zoom.emit()

    def girar(self):
        n = self._pagina
        self.giro = (self.giro + 1) % 4
        self._arrumar()
        self.ir(n)
        self.mudou_zoom.emit()

    def _onde(self):
        n = self.pagina_em(0)
        return n, max(0, -self.retangulo(n).y()) / self.retangulo(n).height()

    def resizeEvent(self, e):
        n, y = self._onde()
        no_topo = self.verticalScrollBar().value() == 0
        self._arrumar()
        if not no_topo:
            self.verticalScrollBar().setValue(round(self.topos[n] + y * self.tamanho(n)[1] * self.escala))
        if self.ajuste:
            self.mudou_zoom.emit()

    # ---- desenho
    def _chave(self, n):
        return "pagina", n, round(self.escala * self.devicePixelRatioF(), 4), self.giro

    def _pedir(self):
        if not self.isVisible():
            return
        vis = list(self.visiveis())
        perto = vis + [n for n in (vis[-1] + 1, vis[0] - 1) if 0 <= n < len(self.doc)]
        self.pintor.pedir("pagina", [k for k in map(self._chave, perto)
                                     if k not in self.cache and k not in self.falhas])
        self.pintor.pedir("texto", [("texto", n, 0, 0) for n in vis if not self.doc.na_memoria(n)])

    def _chegou(self, k, img):
        if k[0] == "mini":
            return
        if k[0] == "pagina":
            if img is None:
                self.falhas.add(k)
            elif self.isVisible():
                self._guardar(k, img)
        self.viewport().update()

    def _guardar(self, k, img):
        velha = self.cache.pop(k, None)
        self.peso += img.sizeInBytes() - (velha.sizeInBytes() if velha else 0)
        self.cache[k] = img
        vis = set(self.visiveis())
        for x in list(self.cache):
            if self.peso <= MEMORIA:
                break
            if x[1] not in vis or x[2:] != k[2:]:
                self.peso -= self.cache.pop(x).sizeInBytes()

    def paintEvent(self, e):
        p = QPainter(self.viewport())
        p.fillRect(e.rect(), visual.mesa())
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for n in self.visiveis():
            r = self.retangulo(n)
            k = self._chave(n)
            img = self.cache.get(k)
            if img:
                self.cache.move_to_end(k)
            else:                           # enquanto a nítida não chega, estica a que houver
                img = next((i for c, i in reversed(self.cache.items()) if c[1] == n and c[3] == self.giro), None)
            if img:
                p.drawImage(r, img)
            else:
                p.fillRect(r, QColor("white"))
                if k in self.falhas:
                    p.setPen(QColor("#6b778d"))
                    p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Não foi possível mostrar esta página")
            self._realces(p, n)
        if self.marcando and not self.canto:
            r = QRectF(0, 0, min(430, self.viewport().width() - 20), 34)
            r.moveCenter(QPointF(self.viewport().width() / 2, 30))
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(visual.AZUL))
            p.drawRoundedRect(r, 8, 8)
            p.setPen(QColor("white"))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, "Desenhe onde vai a assinatura. Esc cancela.")
        if self.canto:
            r = self._moldura()
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.fillRect(r, QColor(29, 95, 209, 40))
            p.setPen(QColor(visual.AZUL))
            p.drawRect(r)

    def _realces(self, p, n):
        achados, sel = self.por_pagina.get(n), self._selecao_na(n)
        pg = self.doc.na_memoria(n)
        if not pg or not (achados or sel):
            return
        t = self._transformar(n)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Multiply)
        for i in achados or ():
            _, a, b = self.achados[i]
            self._cobrir(p, t, pg, a, b, QColor("#ff9d2e" if i == self.foco else "#ffe66b"))
        if sel:
            self._cobrir(p, t, pg, sel[0], sel[1], QColor("#a9ccff"))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

    @staticmethod
    def _cobrir(p, t, pg, a, b, cor):
        for e, c, d, f in pg.faixas(a, b):
            p.fillRect(t.mapRect(QRectF(e, c, d - e, f - c)), cor)

    # ---- seleção
    def _limites(self):
        if self.ancora is None or self.ancora == self.ponta:
            return None
        return min(self.ancora, self.ponta), max(self.ancora, self.ponta)

    def _selecao_na(self, n):
        lim = self._limites()
        if not lim or not lim[0][0] <= n <= lim[1][0]:
            return None
        (n0, a), (n1, b) = lim
        return (a if n == n0 else 0), (b if n == n1 else 1 << 30)

    def tem_selecao(self):
        return self._limites() is not None

    def texto_selecionado(self):
        lim = self._limites()
        if not lim:
            return ""
        partes = []
        for n in range(lim[0][0], lim[1][0] + 1):
            a, b = self._selecao_na(n)
            partes.append(leitor.limpar(self.doc.texto(n)[a:b]))
        return "\n".join(partes)

    def copiar(self):
        if self.tem_selecao():
            QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                QGuiApplication.clipboard().setText(self.texto_selecionado())
            finally:
                QGuiApplication.restoreOverrideCursor()

    def selecionar_tudo(self):
        self.ancora, self.ponta = (0, 0), (len(self.doc) - 1, 1 << 30)
        self.viewport().update()

    def _no_papel(self, pos):
        """(página, x, y em pontos)"""
        n = self.pagina_em(pos.y())
        inversa, _ = self._transformar(n).inverted()
        q = inversa.map(QPointF(pos))
        return n, q.x(), q.y()

    def _link_em(self, pos):
        n, x, y = self._no_papel(pos)
        pg = self.doc.na_memoria(n)
        for (e, t, d, b), alvo in pg.links if pg else ():
            if e <= x <= d and t <= y <= b:
                return alvo
        return None

    # ---- lugar da assinatura
    def marcar_lugar(self, sim=True):
        self.marcando, self.canto = sim, None
        self.apertado = None
        if sim:
            self.ancora = self.ponta = None
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if sim else Qt.CursorShape.ArrowCursor)
        self.viewport().update()

    def _moldura(self):
        n, a, b = self.canto
        return QRectF(a, b).normalized() & self.retangulo(n)

    def _marcar_solto(self):
        r, n = self._moldura(), self.canto[0]
        inversa, _ = self._transformar(n).inverted()
        l, a = self.doc.tamanhos[n]
        q = inversa.mapRect(r)
        if q.width() < 40 or q.height() < 16:       # clique simples: tamanho padrão a partir dali
            o = inversa.map(self.canto[1])
            larg, alt = min(210, l), min(56, a)
            q = QRectF(min(max(0, o.x()), l - larg), min(max(0, o.y()), a - alt), larg, alt)
        self.marcar_lugar(False)
        self.marcou.emit(n, (q.left(), q.top(), q.right(), q.bottom()))

    def mousePressEvent(self, e):
        pos = e.position()
        if self.marcando and e.button() == Qt.MouseButton.LeftButton:
            n = self.pagina_em(pos.y())
            if self.retangulo(n).contains(pos):
                self.canto = n, pos, pos
            return
        if e.button() == Qt.MouseButton.MiddleButton:
            self.mao = pos
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        if e.button() != Qt.MouseButton.LeftButton:
            return
        self.apertado = pos
        n, x, y = self._no_papel(pos)
        ponto = n, self.doc.pagina(n).letra_em(x, y)
        if not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier and self.ancora):
            self.ancora = ponto
        self.ponta = ponto
        self.viewport().update()

    def mouseDoubleClickEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or self.marcando:
            return
        n, x, y = self._no_papel(e.position())
        pg = self.doc.pagina(n)
        i = pg.letra_em(x, y)
        a, b = pg.palavra(i)
        self.ancora, self.ponta = (n, a), (n, b)
        self.viewport().update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self.mao is not None:
            d = pos - self.mao
            self.mao = pos
            self.horizontalScrollBar().setValue(round(self.horizontalScrollBar().value() - d.x()))
            self.verticalScrollBar().setValue(round(self.verticalScrollBar().value() - d.y()))
        elif self.marcando:
            if self.canto:
                self.canto = self.canto[0], self.canto[1], pos
                self.viewport().update()
        elif self.apertado is not None:
            self._estender(pos)
            fora = pos.y() < 0 or pos.y() > self.viewport().height()
            if fora and not self.arrasto.isActive():
                self.arrasto.start()
            elif not fora:
                self.arrasto.stop()
        else:
            alvo = self._link_em(pos)
            n, x, y = self._no_papel(pos)
            pg = self.doc.na_memoria(n)
            self.viewport().setToolTip(alvo if isinstance(alvo, str) else "")
            self.viewport().setCursor(
                Qt.CursorShape.PointingHandCursor if alvo is not None
                else Qt.CursorShape.IBeamCursor if pg and pg.sobre_texto(x, y) else Qt.CursorShape.ArrowCursor)

    def _estender(self, pos):
        if (pos - self.apertado).manhattanLength() < 4 and self.ancora == self.ponta:
            return
        n, x, y = self._no_papel(pos)
        self.ponta = n, self.doc.pagina(n).letra_em(x, y)
        self.viewport().update()

    def _rolar_arrastando(self):
        pos = QPointF(self.viewport().mapFromGlobal(self.cursor().pos()))
        alt = self.viewport().height()
        passo = pos.y() if pos.y() < 0 else max(0, pos.y() - alt)
        self.verticalScrollBar().setValue(round(self.verticalScrollBar().value() + max(-80, min(80, passo))))
        self._estender(QPointF(pos.x(), min(max(pos.y(), 0), alt)))

    def mouseReleaseEvent(self, e):
        self.arrasto.stop()
        if e.button() == Qt.MouseButton.MiddleButton:
            self.mao = None
            self.viewport().setCursor(Qt.CursorShape.CrossCursor if self.marcando else Qt.CursorShape.ArrowCursor)
        if self.marcando:
            if self.canto and e.button() == Qt.MouseButton.LeftButton:
                self.canto = self.canto[0], self.canto[1], e.position()
                self._marcar_solto()
            return
        if e.button() == Qt.MouseButton.LeftButton and self.apertado is not None:
            parado = (e.position() - self.apertado).manhattanLength() < 4
            self.apertado = None
            alvo = self._link_em(e.position()) if parado and not self.tem_selecao() else None
            if isinstance(alvo, str):
                self.abrir_link.emit(alvo)
            elif alvo is not None:
                self.ir(alvo)

    def contextMenuEvent(self, e):
        m = QMenu(self)
        n = self.pagina_em(e.pos().y())
        m.addAction("Copiar", self.copiar).setEnabled(self.tem_selecao())
        m.addAction("Selecionar tudo", self.selecionar_tudo)
        m.addSeparator()
        m.addAction("Salvar a página %d como..." % (n + 1), lambda: self.salvar_pagina.emit(n))
        m.exec(e.globalPos())

    def wheelEvent(self, e):
        if e.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.por_zoom(self.zoom * 1.0015 ** e.angleDelta().y(), e.position())
            e.accept()
        else:
            super().wheelEvent(e)

    def keyPressEvent(self, e):
        T, v = Qt.Key, self.verticalScrollBar()
        k = e.key()
        if k in (T.Key_PageDown, T.Key_Space) and not e.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            v.setValue(v.value() + v.pageStep())
        elif k in (T.Key_PageUp, T.Key_Space):
            v.setValue(v.value() - v.pageStep())
        elif k == T.Key_Home:
            self.ir(0)
        elif k == T.Key_End:
            v.setValue(v.maximum())
        elif k in (T.Key_Left, T.Key_Right) and not self.horizontalScrollBar().maximum():
            self.ir(self._pagina + (1 if k == T.Key_Right else -1))
        elif k == T.Key_Escape and self.marcando:
            self.marcar_lugar(False)
            self.desistiu.emit()
        elif k == T.Key_Escape and self.tem_selecao():
            self.ancora = self.ponta = None
            self.viewport().update()
        else:
            super().keyPressEvent(e)

    # ---- busca
    def buscar(self, termo):
        self.procura.parar()
        self.termo, self.achados, self.por_pagina, self.foco = termo, [], {}, -1
        self.buscando = len(termo.strip()) > 1
        if self.buscando:
            self.procura.comecar(termo)
        self.viewport().update()
        self.mudou_busca.emit()

    def _achou(self, rodada, n, trechos):
        if rodada != self.procura.rodada:
            return
        ini = len(self.achados)
        self.achados += [(n, a, b) for a, b in trechos]
        self.por_pagina[n] = range(ini, len(self.achados))
        if self.foco < 0 and n >= self._pagina:
            self._focar(ini)
        self.viewport().update()
        self.mudou_busca.emit()

    def _acabou(self, rodada):
        if rodada != self.procura.rodada:
            return
        self.buscando = False
        if self.foco < 0 and self.achados:
            self._focar(0)
        self.mudou_busca.emit()

    def outro_achado(self, passo):
        if self.achados:
            self._focar((self.foco + passo) % len(self.achados))
            self.mudou_busca.emit()

    def _focar(self, i):
        self.foco = i
        n, a, b = self.achados[i]
        faixas = self.doc.pagina(n).faixas(a, b)
        if faixas:
            e, t, d, f = faixas[0]
            r = self._transformar(n).mapRect(QRectF(e, t, d - e, f - t))
            vp = self.viewport().rect().adjusted(20, 40, -20, -40)
            if not QRectF(vp).contains(r):
                h, v = self.horizontalScrollBar(), self.verticalScrollBar()
                v.setValue(round(v.value() + r.y() - vp.height() / 3))
                if r.x() < vp.x() or r.right() > vp.right():
                    h.setValue(round(h.value() + r.center().x() - vp.width() / 2))
        self.viewport().update()

    def showEvent(self, e):
        super().showEvent(e)
        self.espera.start()

    def hideEvent(self, e):
        """Aba que saiu da vista devolve a memória. Ao voltar, a página é redesenhada na hora."""
        super().hideEvent(e)
        if not e.spontaneous():
            self.pintor.pedir("pagina", [])
            self.cache.clear()
            self.peso = 0

    def encerrar(self):
        self.procura.parar()
        self.pintor.parar()
        self.doc.fechar()
