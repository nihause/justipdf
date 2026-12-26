# -*- coding: utf-8 -*-
"""Painel lateral: miniaturas das páginas e marcadores do PDF."""
from collections import OrderedDict

from PySide6.QtCore import QAbstractListModel, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QListView, QStyle, QStyledItemDelegate, QTabWidget,
                               QTreeWidget, QTreeWidgetItem)

import visual

LADO = 132
PAPEL = Qt.ItemDataRole.UserRole


class _Paginas(QAbstractListModel):
    def __init__(self, total):
        super().__init__()
        self.total = total

    def rowCount(self, pai=None):
        return 0 if pai is not None and pai.isValid() else self.total

    def data(self, i, papel=Qt.ItemDataRole.DisplayRole):
        if papel in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            return "Página %d" % (i.row() + 1)
        return None


class _Desenho(QStyledItemDelegate):
    def __init__(self, lista):
        super().__init__(lista)
        self.lista = lista

    def sizeHint(self, opcao, i):
        return QSize(LADO + 20, LADO + 40)

    def paint(self, p, o, i):
        p.save()
        marcada = bool(o.state & QStyle.StateFlag.State_Selected)
        if marcada or o.state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(o.rect, QColor(visual.tom("#dbe7fb" if marcada else "#e6eefb")))
        l, a = self.lista.visor.tamanho(i.row())
        f = LADO / max(l, a)
        r = QRectF(0, 0, l * f, a * f)
        r.moveCenter(QRectF(o.rect).center())
        r.moveTop(o.rect.y() + 8 + (LADO - r.height()) / 2)
        img = self.lista.minis.get(self.lista.chave(i.row()))
        if img:
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawPixmap(r, img, QRectF(img.rect()))
        else:
            p.fillRect(r, QColor("white"))
        p.setPen(QPen(QColor(visual.tom(visual.AZUL if marcada else "#cfd7e3")), 2 if marcada else 1))
        p.drawRect(r)
        p.setPen(QColor(visual.tom("#26324a")))
        p.drawText(QRectF(o.rect.x(), o.rect.bottom() - 26, o.rect.width(), 22),
                   Qt.AlignmentFlag.AlignCenter, str(i.row() + 1))
        p.restore()


class Miniaturas(QListView):
    def __init__(self, visor):
        super().__init__()
        self.visor, self.minis = visor, OrderedDict()
        self.setModel(_Paginas(len(visor.doc)))
        self.setItemDelegate(_Desenho(self))
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(40)
        self.espera = QTimer(self, singleShot=True, interval=60)
        self.espera.timeout.connect(self._pedir)
        self.verticalScrollBar().valueChanged.connect(lambda: self.espera.start())
        self.clicked.connect(lambda i: visor.ir(i.row()))
        self.activated.connect(lambda i: visor.ir(i.row()))
        visor.pintor.pronta.connect(self._chegou)
        visor.mudou_pagina.connect(self.marcar)
        self.marcar(visor.pagina)

    def chave(self, n):
        l, a = self.visor.doc.tamanhos[n]
        return "mini", n, round(LADO * self.devicePixelRatioF() / max(l, a), 4), self.visor.giro

    def marcar(self, n):
        self.setCurrentIndex(self.model().index(n, 0))
        self.espera.start()

    def _pedir(self):
        if not self.isVisible():
            return
        alt = LADO + 40
        ini = max(0, self.verticalScrollBar().value() // alt)
        fim = min(len(self.visor.doc), ini + self.viewport().height() // alt + 3)
        self.visor.pintor.pedir("mini", [k for k in map(self.chave, range(ini, fim)) if k not in self.minis])

    def _chegou(self, k, img):
        if k[0] == "mini" and img is not None:
            self.minis[k] = QPixmap.fromImage(img)
            while len(self.minis) > 150:
                self.minis.popitem(last=False)
            self.viewport().update()

    def refazer(self):
        self.espera.start()
        self.viewport().update()

    def showEvent(self, e):
        super().showEvent(e)
        self.scrollTo(self.currentIndex())
        self.espera.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.espera.start()


class Painel(QTabWidget):
    def __init__(self, visor):
        super().__init__()
        self.setObjectName("lateral")
        self.setDocumentMode(True)
        self.tabBar().setDrawBase(False)
        self.minis = Miniaturas(visor)
        self.addTab(self.minis, "Páginas")
        itens = visor.doc.marcadores()
        if itens:
            self.addTab(self._arvore(itens, visor), "Marcadores")

    @staticmethod
    def _arvore(itens, visor):
        t = QTreeWidget()
        t.setHeaderHidden(True)
        t.setUniformRowHeights(True)
        pilha = []
        raizes = []
        for nivel, titulo, pagina in itens:
            i = QTreeWidgetItem([titulo])
            i.setToolTip(0, titulo if pagina is None else "%s\nPágina %d" % (titulo, pagina + 1))
            i.setData(0, PAPEL, pagina)
            del pilha[nivel:]
            if pilha:
                pilha[-1].addChild(i)
            else:
                raizes.append(i)
            pilha.append(i)
        t.addTopLevelItems(raizes)
        if len(itens) <= 60 or len(raizes) == 1:
            t.expandToDepth(0)

        def abrir(i, _=0):
            if i.data(0, PAPEL) is not None:
                visor.ir(i.data(0, PAPEL))
        t.itemClicked.connect(abrir)
        t.itemActivated.connect(abrir)
        return t
