# -*- coding: utf-8 -*-
"""Ícones, cores e estilo. A paleta é a mesma do JustiEditor."""
import re
from pathlib import Path

from PySide6.QtCore import Property, QByteArray, QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QStackedWidget, QToolButton,
                               QVBoxLayout, QWidget)

PASTA = Path(__file__).resolve().parent
LOGO = PASTA / "icones" / "justipdf.png"
AZUL, TINTA = "#1d5fd1", "#33415c"

DESENHOS = {
    "abrir": "M3 19V5h6l2 3h10v11z",
    "salvar_pagina": "M6 3h8l4 4v14H6z M12 9v8 M9 14l3 3 3-3",
    "imprimir": "M7 9V3h10v6 M7 17H4V9h16v8h-3 M7 14h10v7H7z",
    "painel": "M3 5h18v14H3z M9 5v14",
    "acima": "M6 15l6-6 6 6",
    "abaixo": "M6 9l6 6 6-6",
    "menos": "M5 12h14",
    "mais": "M5 12h14 M12 5v14",
    "largura": "M3 5v14 M21 5v14 M7 12h10 M10 9l-3 3 3 3 M14 9l3 3-3 3",
    "inteira": "M6 3h12v18H6z M12 7v10 M10 9l2-2 2 2 M10 15l2 2 2-2",
    "girar": "M20 12a8 8 0 1 1-2.5-5.8 M20 3v4h-4",
    "assinar": "M3 20c3 0 3-4 5-4s1 3 3 3 2-2 4-2 M10 14l1-4 8-8 3 3-8 8z",
    "fechar": "M6 3h8l4 4v14H6z M9.500 11l5 5 M14.500 11l-5 5",
    "cheia": "M4 9V4h5 M20 9V4h-5 M4 15v5h5 M20 15v5h-5",
    "recolher": "M6 15l6-6 6 6 M5 4h14",
    "atualizar": "M20 12a8 8 0 1 1-2.500-5.800 M20 3v4.500h-4.500",
    "fixar": "M9 4h6l-1 6 3 3H7l3-3z M12 13v7",
    "fixado": "M9 4h6l-1 6 3 3H7l3-3z M12 13v7 M10.500 5v6 M12 5v7 M13.500 5v6 M9.500 12h5",
    "padrao": "M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.500-7-4.500-7-9V6z M8.500 12l2.500 2.500 4.500-5",
    "sobre": "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18 M12 11v6 M12 7.5h.01",
}

ESCURO = False
NOITE = {"#ffffff": "#1b2333", "#26324a": "#e3e9f4", "#e6eaf1": "#2a3449", "#6b778d": "#9aa7bd",
         "#1d5fd1": "#4d8df5", "#f7f9fc": "#212b3e", "#dde3ec": "#313d55", "#7a869b": "#8f9cb3",
         "#e6eefb": "#2c3b58", "#d3e1f8": "#354768", "#dbe7fb": "#2f4470", "#9dbdf0": "#4d71b3",
         "#174fb0": "#3c78d8", "#cfd7e3": "#3b4964", "#5b6880": "#a3b0c6", "#a5afbf": "#66738b",
         "#b3bdcc": "#4a5873", "#8e9bb0": "#64748f", "#d5dce6": "#3b4964", "#33415c": "#d5deed", "#b4bccb": "#56627a"}


def tom(cor):
    return NOITE.get(cor.lower(), cor) if ESCURO else cor


def mesa():
    return QColor("#0f1522" if ESCURO else "#e4e9f1")


def folha_de_estilo():
    seta = PASTA / "icones" / ("seta_escura.svg" if ESCURO else "seta.svg")
    return re.sub("#[0-9a-f]{6}", lambda m: tom(m.group()), ESTILO).replace(
        "BRANCO", "white").replace("CERTO", (PASTA / "icones" / "certo.svg").as_posix()).replace("SETA", seta.as_posix()).replace("FECHAR", (PASTA / "icones" / "fechar.svg").as_posix())


def _pintar(nome, cor):
    pm = QPixmap(72, 72)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    QSvgRenderer(QByteArray((
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="%s" fill="none" stroke="%s" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>'
        % (DESENHOS[nome], cor if cor == "#ffffff" else tom(cor))).encode())).render(p)
    p.end()
    pm.setDevicePixelRatio(3)
    return pm


def icone(nome, cor=TINTA):
    i = QIcon(_pintar(nome, cor))
    i.addPixmap(_pintar(nome, "#b4bccb"), QIcon.Mode.Disabled)
    return i


def botao(acao, grande=False, texto=False, nome=None):
    b = QToolButton()
    b.setDefaultAction(acao)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    if grande:
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        b.setIconSize(QSize(26, 26))
        b.setMinimumSize(68, 66)
    else:
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon if texto and not acao.icon().isNull()
                             else Qt.ToolButtonStyle.ToolButtonTextOnly if acao.icon().isNull()
                             else Qt.ToolButtonStyle.ToolButtonIconOnly)
        b.setIconSize(QSize(20, 20))
        b.setMinimumSize(30, 29)
    if nome:
        b.setObjectName(nome)
    return b


def linhas(*filas):
    """Empilha filas de botões."""
    v = QVBoxLayout()
    v.setSpacing(3)
    for fila in filas:
        h = QHBoxLayout()
        h.setSpacing(2)
        for w in fila:
            h.addWidget(w)
        h.addStretch(1)
        v.addLayout(h)
    return v


class Faixa(QWidget):
    """Topo da janela: logotipo, abas e, embaixo, os botões da aba escolhida."""

    def __init__(self, logotipo):
        super().__init__()
        self.setObjectName("faixa")
        fora = QVBoxLayout(self)
        fora.setContentsMargins(0, 0, 0, 0)
        fora.setSpacing(0)
        topo = QFrame()
        topo.setObjectName("topo")
        self.topo = QHBoxLayout(topo)
        self.topo.setContentsMargins(12, 0, 12, 0)
        self.topo.setSpacing(2)
        marca = QLabel()
        marca.setPixmap(QIcon(str(logotipo)).pixmap(QSize(30, 30)))
        self.topo.addWidget(marca)
        self.topo.addSpacing(10)
        self.grupo = QButtonGroup(self)
        self.pilha = QStackedWidget()
        self.pilha.setFixedHeight(100)
        self.abas = {}
        self.fim_abas = self.topo.count()
        self.topo.addStretch(1)
        fora.addWidget(topo)
        fora.addWidget(self.pilha)

    def aba(self, nome, grupos):
        """grupos = [(legenda, layout ou widget), ...]"""
        b = QToolButton()
        b.setObjectName("aba")
        b.setText(nome)
        b.setCheckable(True)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.grupo.addButton(b)
        self.topo.insertWidget(self.fim_abas, b)
        self.fim_abas += 1
        pag = QFrame()
        pag.setObjectName("pagina")
        linha = QHBoxLayout(pag)
        linha.setContentsMargins(12, 6, 12, 4)
        linha.setSpacing(8)
        for i, (legenda, conteudo) in enumerate(grupos):
            if i:
                r = QFrame()
                r.setObjectName("risco")
                r.setFixedSize(1, 66)
                linha.addWidget(r)
            c = QVBoxLayout()
            c.setSpacing(1)
            c.addLayout(conteudo)
            c.addStretch(1)
            t = QLabel(legenda)
            t.setObjectName("grupo")
            t.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            c.addWidget(t)
            linha.addLayout(c)
        linha.addStretch(1)
        self.pilha.addWidget(pag)
        b.toggled.connect(lambda on, p=pag: on and self.pilha.setCurrentWidget(p))
        self.abas[nome] = b

    def abrir(self, nome):
        self.abas[nome].setChecked(True)

    def atual(self):
        return next((n for n, b in self.abas.items() if b.isChecked()), None)


class ChaveTema(QAbstractButton):
    """Chave deslizante: sol no claro, lua no escuro."""

    def __init__(self, escuro):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(escuro)
        self.setFixedSize(52, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setToolTip("Tema claro ou escuro")
        self._pos = 1.0 if escuro else 0.0
        self.anim = QPropertyAnimation(self, b"pos_", self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.toggled.connect(self._andar)

    def _andar(self, on):
        self.anim.stop()
        self.anim.setStartValue(self._pos)
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def _ler(self):
        return self._pos

    def _por(self, v):
        self._pos = v
        self.update()

    pos_ = Property(float, _ler, _por)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = self._pos
        a, b = QColor("#dbe7fb"), QColor("#2b3a57")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(*(int(x + (y - x) * k) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))))
        p.drawRoundedRect(QRectF(0, 0, 52, 26), 13, 13)
        c = QPointF(13 + 26 * k, 13)
        p.setBrush(QColor("#ffffff") if k < 0.5 else QColor("#101828"))
        p.drawEllipse(c, 10.5, 10.5)
        if k < 0.5:
            p.setBrush(QColor("#f08a12"))
            p.drawEllipse(c, 3.6, 3.6)
            p.setPen(QPen(QColor("#f08a12"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7)):
                p.drawLine(c + QPointF(dx, dy) * 5.6, c + QPointF(dx, dy) * 7.4)
        else:
            lua, corte = QPainterPath(), QPainterPath()
            lua.addEllipse(c, 6.2, 6.2)
            corte.addEllipse(c + QPointF(3.2, -2.4), 5.4, 5.4)
            p.setBrush(QColor("#ffd479"))
            p.drawPath(lua.subtracted(corte))


ESTILO = """
QMainWindow, QStatusBar, #faixa { background:#ffffff; }
QWidget { color:#26324a; }
#topo { background:#ffffff; border-bottom:1px solid #e6eaf1; }
#aba { border:0; border-bottom:3px solid transparent; padding:9px 14px 7px 14px; font-size:13px; background:transparent; }
#aba:hover { color:#1d5fd1; }
#aba:checked { color:#1d5fd1; border-bottom-color:#f08a12; font-weight:600; }
#pagina { background:#f7f9fc; border-bottom:1px solid #dde3ec; }
#grupo { color:#7a869b; font-size:11px; }
#risco { background:#dde3ec; }
#fraco { color:#6b778d; }
#inicio { background:#f7f9fc; }
#sobre_nome { font-size:24px; font-weight:700; }
#sobre_autor { font-size:15px; font-weight:600; margin-top:10px; }
#previa { background:BRANCO; border:1px solid #cfd7e3; border-radius:6px; color:#6b778d; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid #8e9bb0; border-radius:3px; background:#ffffff; }
QCheckBox::indicator:checked { background:#1d5fd1; border-color:#1d5fd1; image:url("CERTO"); }
QProgressBar { border:0; border-radius:3px; background:#dde3ec; max-height:6px; }
QProgressBar::chunk { background:#1d5fd1; border-radius:3px; }
QPushButton:disabled { color:#a5afbf; }
#titulo { font-size:26px; font-weight:700; }
QToolButton { border:1px solid transparent; border-radius:6px; padding:4px; background:transparent; }
QToolButton:hover { background:#e6eefb; }
QToolButton:pressed { background:#d3e1f8; }
QToolButton:checked { background:#dbe7fb; border-color:#9dbdf0; }
QToolButton::menu-indicator { image:none; }
QComboBox, QLineEdit { background:#ffffff; border:1px solid #cfd7e3; border-radius:6px; padding:4px 7px;
  selection-background-color:#1d5fd1; selection-color:BRANCO; }
QComboBox:hover, QLineEdit:focus, QComboBox:focus { border-color:#1d5fd1; }
QComboBox::drop-down { border:0; width:20px; }
QComboBox::down-arrow { image:url("SETA"); width:11px; height:11px; }
QPushButton { background:#ffffff; border:1px solid #cfd7e3; border-radius:6px; padding:5px 11px; }
QPushButton:hover { background:#e6eefb; border-color:#9dbdf0; }
#principal { background:#1d5fd1; color:BRANCO; border:0; border-radius:7px; padding:7px 16px; font-weight:600; }
#principal:hover, #principal:checked { background:#174fb0; }
#principal:disabled { background:#b3bdcc; }
QTabWidget::pane { border:0; }
QTabBar { background:#f7f9fc; }
QTabBar::tab { background:#f7f9fc; color:#5b6880; border:0; border-bottom:3px solid transparent; padding:7px 10px;
  max-width:230px; }
QTabBar::tab:selected { background:#ffffff; color:#1d5fd1; border-bottom-color:#f08a12; }
QTabBar::tab:hover { color:#1d5fd1; }
QTabBar::close-button { image:url("FECHAR"); subcontrol-position:right; }
QTabBar::close-button:hover { background:#d3e1f8; border-radius:4px; }
#lateral QTabBar::tab { padding:7px 14px; }
#lateral { background:#f7f9fc; }
QSplitter::handle { background:#dde3ec; }
QMenu { background:#ffffff; border:1px solid #cfd7e3; padding:5px; }
QMenu::item { padding:6px 22px 6px 12px; border-radius:5px; }
QMenu::item:selected { background:#e6eefb; color:#1d5fd1; }
QMenu::item:disabled { color:#a5afbf; }
QMenu::separator { height:1px; background:#e6eaf1; margin:5px 4px; }
QScrollBar:vertical { background:transparent; width:13px; margin:0; }
QScrollBar::handle:vertical { background:#b3bdcc; border-radius:4px; min-height:36px; margin:2px 3px; }
QScrollBar::handle:vertical:hover { background:#8e9bb0; }
QScrollBar:horizontal { background:transparent; height:13px; }
QScrollBar::handle:horizontal { background:#b3bdcc; border-radius:4px; min-width:36px; margin:3px 2px; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
QToolTip { background:#26324a; color:#ffffff; border:0; padding:5px; }
QDialog, QMessageBox { background:#f7f9fc; }
QListWidget, QListView, QTreeWidget { background:#f7f9fc; border:0; outline:0; }
#recentes { background:#ffffff; }
#limpa { border:0; background:transparent; }
#titulo_pagina { font-size:19px; font-weight:600; }
#nome_peca { font-size:17px; font-weight:600; }
#ficha { background:#f7f9fc; border:1px solid #dde3ec; border-radius:8px; }
QStatusBar { border-top:1px solid #dde3ec; }
QStatusBar::item { border:0; }
QStatusBar QLabel { color:#5b6880; padding:2px 6px; }
QSlider::groove:horizontal { height:4px; background:#d5dce6; border-radius:2px; }
QSlider::sub-page:horizontal { background:#1d5fd1; border-radius:2px; }
QSlider::handle:horizontal { width:14px; height:14px; margin:-5px 0; border-radius:7px; background:#1d5fd1; }
QTreeWidget::item { padding:4px 2px; }
QListView::item:hover, QTreeWidget::item:hover { background:#e6eefb; color:#26324a; }
QListView::item:selected, QTreeWidget::item:selected { background:#dbe7fb; color:#26324a; }
QAbstractItemView { background:#ffffff; color:#26324a; selection-background-color:#dbe7fb; selection-color:#26324a; }
"""
