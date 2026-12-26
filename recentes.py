# -*- coding: utf-8 -*-
"""Tela Recentes: PDFs abertos, pastas usadas e as informações do arquivo escolhido. Irmã da tela do JustiEditor."""
import os
import re
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QImage, QPainter
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMenu, QPushButton, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

import leitor
import preferencias
import visual

CNJ = re.compile(r"(?<!\d)\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}(?!\d)")
CAMINHO, DADOS, SUMIU = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1, Qt.ItemDataRole.UserRole + 2


def quando(t):
    d = datetime.fromtimestamp(t)
    dias = (datetime.now().date() - d.date()).days
    return ("Hoje, " if dias == 0 else "Ontem, " if dias == 1 else d.strftime("%d/%m/%Y, ")) + d.strftime("%H:%M")


def grupo(x):
    if x.get("fixado"):
        return "Fixados"
    dias = (datetime.now().date() - datetime.fromtimestamp(x.get("quando", 0)).date()).days
    return "Hoje" if dias <= 0 else "Ontem" if dias == 1 else "Últimos 7 dias" if dias < 7 else "Mais antigos"


def informacoes(caminho, pagina=0):
    """Lê o que interessa do PDF, com a imagem da página em que a leitura parou. Pode demorar em pasta de rede."""
    try:
        s = os.stat(caminho)
    except OSError:
        return {"erro": "Não achei este arquivo. Ele pode ter mudado de lugar ou de nome."}
    d = {"tamanho": s.st_size, "alterado": s.st_mtime}
    try:
        doc = leitor.Leitor(caminho)
    except leitor.PrecisaSenha:
        return {**d, "erro": "Protegido por senha"}
    except leitor.ErroPDF as e:
        return {**d, "erro": str(e)}
    try:
        n = min(max(0, pagina), len(doc) - 1)
        processo = CNJ.search(Path(caminho).name)
        for i in range(min(3, len(doc))):
            processo = processo or CNJ.search(leitor.limpar(doc.texto(i)))
        r = doc.pintar(n, 1000 / max(doc.tamanhos[n]))
        d.update(doc.resumo(), paginas=len(doc), pagina=n, processo=processo.group() if processo else "",
                 imagem=QImage(*r, QImage.Format.Format_RGB32).copy() if r else None)
    finally:
        doc.fechar()
    return d


def tamanho(n):
    return "%d KB" % max(1, round(n / 1024)) if n < 1024 * 1024 else ("%.1f MB" % (n / 1048576)).replace(".", ",")


class _Linha(QStyledItemDelegate):
    """Ícone, nome, pasta, data e o alfinete, como na lista do Word."""
    ALTURA = 54

    def __init__(self, lista, icone, pasta=False):
        super().__init__(lista)
        self.icone, self.pasta = icone, pasta

    def sizeHint(self, _, i):
        return QSize(100, self.ALTURA if i.data(CAMINHO) else 34)

    def alfinete(self, r):
        return QRect(r.right() - 38, r.top() + (r.height() - 26) // 2, 26, 26)

    def paint(self, p, op, i):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, tom = op.rect, lambda c: QColor(visual.tom(c))
        fonte = QFont(op.font)
        if not i.data(CAMINHO):                     # título de grupo ou aviso
            fonte.setBold(bool(i.data(DADOS)))
            p.setFont(fonte)
            p.setPen(tom("#1d5fd1" if i.data(DADOS) else "#6b778d"))
            p.drawText(r.adjusted(12, 6, -8, 0), Qt.AlignmentFlag.AlignVCenter, i.data())
            p.restore()
            return
        sobre = bool(op.state & QStyle.StateFlag.State_MouseOver)
        if op.state & QStyle.StateFlag.State_Selected or sobre:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(tom("#dbe7fb" if op.state & QStyle.StateFlag.State_Selected else "#e6eefb"))
            p.drawRoundedRect(r.adjusted(2, 1, -2, -1), 7, 7)
        x, sumiu = i.data(DADOS) or {}, i.data(SUMIU)
        icone = visual.icone("abrir") if self.pasta else self.icone
        icone.paint(p, QRect(r.left() + 12, r.top() + 11, 32, 32),
                    mode=QIcon.Mode.Disabled if sumiu else QIcon.Mode.Normal)
        fim = r.right() - 14
        if not self.pasta:
            if sobre or x.get("fixado"):
                nome = "fixado" if x.get("fixado") else "fixar"
                visual.icone(nome).paint(p, self.alfinete(r).adjusted(4, 4, -4, -4))
            fim = r.right() - 46
            p.setFont(fonte)
            p.setPen(tom("#6b778d"))
            data = quando(x.get("quando", 0))
            larg = QFontMetrics(fonte).horizontalAdvance(data)
            p.drawText(QRect(fim - larg, r.top() + 7, larg, 20), Qt.AlignmentFlag.AlignVCenter, data)
            curto = fim - larg - 14
        else:
            curto = fim
        esq = r.left() + 56
        fm = QFontMetrics(fonte)
        p.setFont(fonte)
        p.setPen(tom("#6b778d"))
        abaixo = "Arquivo não encontrado" if sumiu else x["pasta"]
        p.drawText(QRect(esq, r.top() + 27, fim - esq, 20), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(abaixo, Qt.TextElideMode.ElideMiddle, fim - esq))
        fonte.setPointSizeF(fonte.pointSizeF() + 1)
        fonte.setWeight(QFont.Weight.DemiBold)
        p.setFont(fonte)
        p.setPen(tom("#a5afbf" if sumiu else "#26324a"))
        p.drawText(QRect(esq, r.top() + 7, curto - esq, 20), Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(fonte).elidedText(i.data(), Qt.TextElideMode.ElideMiddle, curto - esq))
        p.restore()


class _Lista(QListWidget):
    fixou = Signal(str)

    def __init__(self, icone, pasta=False):
        super().__init__()
        self.setObjectName("limpa")
        self.setMouseTracking(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.linha = _Linha(self, icone, pasta)
        self.setItemDelegate(self.linha)

    def _no_alfinete(self, e):
        i = self.itemAt(e.position().toPoint())
        if i and i.data(CAMINHO) and not self.linha.pasta and self.linha.alfinete(
                self.visualItemRect(i)).contains(e.position().toPoint()):
            return i.data(CAMINHO)

    def mousePressEvent(self, e):
        c = self._no_alfinete(e) if e.button() == Qt.MouseButton.LeftButton else None
        if c:
            self.fixou.emit(c)
        else:
            super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if not self._no_alfinete(e):
            super().mouseDoubleClickEvent(e)


def _rotulo(texto="", nome="", copiar=False):
    r = QLabel(texto)
    r.setObjectName(nome)
    r.setWordWrap(True)
    r.setTextFormat(Qt.TextFormat.PlainText)
    if copiar:
        r.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return r


class _Folha(QWidget):
    """Prévia da página, do tamanho que couber."""

    def __init__(self):
        super().__init__()
        self.img, self.aviso = None, ""
        self.setMinimumHeight(120)

    def por(self, img, aviso=""):
        self.img, self.aviso = img, aviso
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        if self.img is None:
            p.setPen(QColor(visual.tom("#6b778d")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.aviso)
            return
        f = min((self.width() - 2) / self.img.width(), (self.height() - 2) / self.img.height())
        r = QRectF(0, 1, self.img.width() * f, self.img.height() * f)
        r.moveLeft((self.width() - r.width()) / 2)
        t = self.devicePixelRatioF()                # reduzir a imagem antes deixa a letra miúda mais limpa
        p.drawImage(r, self.img.scaled(round(r.width() * t), round(r.height() * t),
                                       mode=Qt.TransformationMode.SmoothTransformation))
        p.setPen(QColor(visual.tom("#cfd7e3")))
        p.drawRect(r)


class Pagina(QWidget):
    abrir = Signal(str)             # abrir o PDF
    pasta = Signal(str)             # escolher um arquivo nessa pasta
    sair = Signal()
    _veio = Signal(str, object)
    _sumidos = Signal(object)

    def __init__(self, icone):
        super().__init__()
        self.setObjectName("recentes")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.atual = None
        icone = QIcon(str(icone))
        fora = QHBoxLayout(self)
        fora.setContentsMargins(28, 20, 28, 20)
        fora.setSpacing(24)

        c = QVBoxLayout()
        topo = QHBoxLayout()
        topo.addWidget(_rotulo("PDFs recentes", "titulo_pagina"), 1)
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText("Procurar pelo nome ou pela pasta")
        self.filtro.setClearButtonEnabled(True)
        self.filtro.setFixedWidth(280)
        self.filtro.textChanged.connect(self.encher)
        self.filtro.installEventFilter(self)
        topo.addWidget(self.filtro)
        c.addLayout(topo)
        self.arquivos = _Lista(icone)
        self.arquivos.currentItemChanged.connect(lambda i, _: self._mostrar(i))
        self.arquivos.itemActivated.connect(self._abrir)
        self.arquivos.fixou.connect(self._fixar)
        self.arquivos.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.arquivos.customContextMenuRequested.connect(self._menu)
        c.addWidget(self.arquivos, 1)
        pe = QHBoxLayout()
        pe.addWidget(_rotulo("Um clique mostra as informações. Dois cliques abrem o PDF.", "fraco"), 1)
        limpar = QPushButton("Limpar lista")
        limpar.setToolTip("Só esvazia esta lista. Os arquivos continuam onde estão, e os fixados ficam.")
        limpar.clicked.connect(lambda: (preferencias.esquecer(), self.encher()))
        pe.addWidget(limpar)
        c.addLayout(pe)
        fora.addLayout(c, 6)

        self.lado = QWidget()
        c = QVBoxLayout(self.lado)
        c.setContentsMargins(0, 0, 0, 0)
        t = _rotulo("Pastas recentes", "titulo_pagina")
        t.setMinimumHeight(self.filtro.sizeHint().height())
        c.addWidget(t)
        self.pastas = _Lista(icone, True)
        self.pastas.itemClicked.connect(lambda i: i.data(CAMINHO) and self.pasta.emit(i.data(CAMINHO)))
        c.addWidget(self.pastas, 1)
        fora.addWidget(self.lado, 4)

        self.ficha = QFrame()
        self.ficha.setObjectName("ficha")
        v = QVBoxLayout(self.ficha)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(8)
        self.nome = _rotulo("", "nome_peca", True)
        self.onde = _rotulo("", "fraco", True)
        v.addWidget(self.nome)
        v.addWidget(self.onde)
        h = QHBoxLayout()
        self.b_abrir, self.b_pasta = QPushButton("Abrir PDF"), QPushButton("Mostrar na pasta")
        self.b_abrir.setObjectName("principal")
        self.b_abrir.clicked.connect(lambda: self.atual and self.abrir.emit(self.atual))
        self.b_pasta.clicked.connect(lambda: self.atual and mostrar_na_pasta(self.atual))
        h.addWidget(self.b_abrir)
        h.addWidget(self.b_pasta)
        h.addStretch(1)
        v.addLayout(h)
        self.grade = QGridLayout()
        self.grade.setHorizontalSpacing(14)
        self.grade.setVerticalSpacing(5)
        self.grade.setColumnStretch(1, 1)
        v.addSpacing(6)
        v.addLayout(self.grade)
        v.addSpacing(6)
        self.previa = _Folha()
        v.addWidget(self.previa, 1)
        fora.addWidget(self.ficha, 5)
        self._veio.connect(self._chegou)
        self._sumidos.connect(self._marcar_sumidos)

    # ---- listas
    def encher(self, *_):
        antes, busca = self.atual, self.filtro.text().lower().split()
        todas = preferencias.recentes()
        self.arquivos.blockSignals(True)
        self.arquivos.clear()
        self.pastas.clear()
        ultimo, escolhida, vistas = None, None, set()
        for x in sorted(todas, key=lambda x: not x.get("fixado")):
            c = Path(x["arquivo"])
            if not all(b in str(c).lower() for b in busca):
                continue
            g = grupo(x)
            if g != ultimo:
                self._aviso(self.arquivos, g, True)
                ultimo = g
            i = QListWidgetItem(c.name)
            i.setData(CAMINHO, str(c))
            i.setData(DADOS, {**x, "pasta": str(c.parent)})
            i.setToolTip(str(c))
            self.arquivos.addItem(i)
            if escolhida is None or str(c) == antes:
                escolhida = i
        for x in todas:
            c = Path(x["arquivo"]).parent
            chave = os.path.normcase(str(c))
            if chave in vistas or not all(b in str(c).lower() for b in busca):
                continue
            vistas.add(chave)
            i = QListWidgetItem(c.name or str(c))
            i.setData(CAMINHO, str(c))
            i.setData(DADOS, {"pasta": str(c)})
            i.setToolTip("Abrir um PDF de %s" % c)
            self.pastas.addItem(i)
        if escolhida is None:
            self._aviso(self.arquivos, "Nada encontrado" if busca else "Os PDFs que você abrir aparecem aqui.")
        self.arquivos.blockSignals(False)
        if escolhida is not None:
            self.arquivos.setCurrentItem(escolhida)
            if str(escolhida.data(CAMINHO)) != antes:
                self.arquivos.scrollToTop()
        self._mostrar(escolhida)
        caminhos = [x["arquivo"] for x in todas]
        threading.Thread(target=lambda: self._mandar(
            self._sumidos, {c for c in caminhos if not os.path.exists(c)}), daemon=True).start()

    @staticmethod
    def _aviso(lista, texto, titulo=False):
        i = QListWidgetItem(texto)
        i.setData(DADOS, titulo)
        i.setFlags(Qt.ItemFlag.NoItemFlags)
        lista.addItem(i)

    @staticmethod
    def _mandar(sinal, *x):
        try:
            sinal.emit(*x)
        except RuntimeError:
            pass                                    # o programa já fechou

    def _marcar_sumidos(self, quais):
        for n in range(self.arquivos.count()):
            i = self.arquivos.item(n)
            if i.data(CAMINHO):
                i.setData(SUMIU, i.data(CAMINHO) in quais)

    def _abrir(self, i):
        if i.data(CAMINHO):
            self.abrir.emit(i.data(CAMINHO))

    def _fixar(self, caminho):
        preferencias.fixar(caminho)
        self.encher()

    def _menu(self, ponto):
        i = self.arquivos.itemAt(ponto)
        c = i.data(CAMINHO) if i else None
        if not c:
            return
        m = QMenu(self)
        m.addAction("Abrir PDF", lambda: self.abrir.emit(c))
        m.addAction("Mostrar na pasta", lambda: mostrar_na_pasta(c))
        m.addAction("Desafixar" if i.data(DADOS).get("fixado") else "Fixar no topo", lambda: self._fixar(c))
        m.addSeparator()
        m.addAction("Tirar da lista", lambda: (preferencias.esquecer(c), self.encher()))
        m.exec(self.arquivos.viewport().mapToGlobal(ponto))

    # ---- ficha do arquivo
    def _mostrar(self, i):
        c = i.data(CAMINHO) if i is not None else None
        self.atual = c
        self.ficha.setVisible(bool(c))
        if not c:
            return
        self.nome.setText(Path(c).stem)
        self.onde.setText(str(Path(c).parent))
        x = i.data(DADOS)
        self.previa.por(None, "Lendo o arquivo...")
        self._preencher([("Aberto em", quando(x.get("quando", 0)))])
        n = x.get("pagina") if isinstance(x.get("pagina"), int) else 0

        def ler():
            if self.atual == c:                     # quem passa rápido pela lista não espera por todos
                self._mandar(self._veio, c, informacoes(c, n))
        threading.Thread(target=ler, daemon=True).start()

    def _chegou(self, caminho, d):
        if caminho != self.atual:
            return
        x = preferencias.onde_parou(caminho)
        self.b_abrir.setEnabled("tamanho" in d)
        linhas = [("Processo", d.get("processo")), ("Título", d.get("titulo")), ("Autor", d.get("autor")),
                  ("Aberto em", quando(x.get("quando", 0)))]
        if "paginas" in d:
            linhas.append(("Parou na", "Página %d de %d" % (d["pagina"] + 1, d["paginas"])))
        if d.get("assinaturas"):
            linhas.append(("Assinaturas", "1 digital" if d["assinaturas"] == 1 else "%d digitais" % d["assinaturas"]))
        if d.get("criado"):
            linhas.append(("Criado em", quando(d["criado"])))
        if "tamanho" in d:
            linhas += [("Alterado em", quando(d["alterado"])), ("Tamanho", tamanho(d["tamanho"]))]
        self._preencher(linhas)
        self.previa.por(d.get("imagem"), d.get("erro", ""))

    def _preencher(self, linhas):
        while self.grade.count():
            w = self.grade.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        for n, (nome, valor) in enumerate((a, b) for a, b in linhas if b):
            r = _rotulo(nome, "fraco")
            r.setWordWrap(False)
            self.grade.addWidget(r, n, 0, Qt.AlignmentFlag.AlignTop)
            self.grade.addWidget(_rotulo(valor, copiar=True), n, 1)

    # ---- teclado e tamanho
    def eventFilter(self, w, e):
        if e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Down, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if e.key() == Qt.Key.Key_Down:
                self.arquivos.setFocus()
            elif self.atual:
                self.abrir.emit(self.atual)
            return True
        return super().eventFilter(w, e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.sair.emit()
        else:
            super().keyPressEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.lado.setVisible(self.width() >= 1250)  # em janela estreita as pastas dão lugar ao resto


def mostrar_na_pasta(caminho):
    if os.name == "nt":
        if os.path.exists(caminho):
            subprocess.Popen('explorer /select,"%s"' % os.path.normpath(caminho))
        elif os.path.isdir(os.path.dirname(caminho)):
            os.startfile(os.path.dirname(caminho))
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", os.path.dirname(caminho)])
