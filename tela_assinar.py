# -*- coding: utf-8 -*-
"""Janela de assinatura: escolha do certificado, desenho do carimbo e andamento."""
import os
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPageSize, QPainter, QPdfWriter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QProgressBar, QPushButton, QVBoxLayout)

import assinatura
import preferencias


def desenhar(p, area, nome, quando):
    """O carimbo. O texto cresce ou diminui para caber no retângulo."""
    fuso = quando.strftime("%z")
    linhas = [("Assinado digitalmente por", False), (nome, True),
              ("Data: %s %s:%s" % (quando.strftime("%d/%m/%Y %H:%M:%S"), fuso[:3], fuso[3:5]), False),
              ("Certificado ICP-Brasil", False)]
    barra = min(3.0, area.width() * 0.02)
    p.fillRect(QRectF(area.x(), area.y(), barra, area.height()), QColor("#f08a12"))
    texto = area.adjusted(barra * 3, 0, 0, 0)
    fonte = QFont("Arial")
    fonte.setHintingPreference(QFont.HintingPreference.PreferNoHinting)

    def medida(forte):
        fonte.setBold(forte)
        fonte.setPixelSize(100)
        return QFontMetricsF(fonte)
    maior = max(medida(f).horizontalAdvance(t) for t, f in linhas) / 100
    corpo = min(texto.width() / maior * 0.98, area.height() / (len(linhas) * 1.25), 14)
    y = texto.y() + (texto.height() - corpo * 1.25 * len(linhas)) / 2
    p.setPen(QColor("#1b2333"))
    for t, forte in linhas:
        medida(forte)
        p.save()
        p.translate(texto.x(), y + corpo)
        p.scale(corpo / 100, corpo / 100)
        p.setFont(fonte)
        p.drawText(0, 0, t)
        p.restore()
        y += corpo * 1.25


def gravar_carimbo(arquivo, larg, alt, giro, nome, quando):
    """PDF do tamanho exato da caixa. giro é o da página, para o texto ficar em pé na leitura."""
    e = QPdfWriter(str(arquivo))
    e.setResolution(720)
    e.setPageSize(QPageSize(QSizeF(larg, alt), QPageSize.Unit.Point, "carimbo",
                            QPageSize.SizeMatchPolicy.ExactMatch))
    e.setPageMargins(QMarginsF(0, 0, 0, 0))
    p = QPainter(e)
    p.scale(10, 10)
    if giro == 1:
        p.translate(0, alt)
    elif giro == 2:
        p.translate(larg, alt)
    elif giro == 3:
        p.translate(larg, 0)
    p.rotate({0: 0, 1: -90, 2: 180, 3: 90}[giro])
    desenhar(p, QRectF(0, 0, alt, larg) if giro % 2 else QRectF(0, 0, larg, alt), nome, quando)
    p.end()


class Assinar(QDialog):
    acabou = Signal(object)             # None ou o erro

    def __init__(self, pai, caminho, doc, pagina, area, certificados):
        super().__init__(pai)
        self.caminho, self.doc, self.pagina, self.certs = caminho, doc, pagina, certificados
        self.caixa, self.giro = doc.para_o_pdf(pagina, area)
        self.destino, self.ocupado = None, False
        self.setWindowTitle("Assinar com certificado digital")
        self.setFixedWidth(480)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(8)
        v.addWidget(QLabel("Certificado"))
        self.lista = QComboBox()
        for c in certificados:
            self.lista.addItem("%s, vale até %s" % (c.nome, c.fim.strftime("%d/%m/%Y")))
        ultimo = preferencias.ler().get("certificado")
        self.lista.setCurrentIndex(next((i for i, c in enumerate(certificados) if c.id == ultimo), 0))
        self.lista.currentIndexChanged.connect(self._previa)
        v.addWidget(self.lista)
        self.mostrar = QCheckBox("Mostrar o carimbo na página %d" % (pagina + 1))
        self.mostrar.setChecked(True)
        self.mostrar.toggled.connect(self._previa)
        v.addWidget(self.mostrar)
        self.quadro = QLabel()
        self.quadro.setObjectName("previa")
        self.quadro.setFixedHeight(120)
        self.quadro.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(self.quadro)
        self.nota = QLabel("O PDF original não muda. A assinatura vai para um arquivo novo.")
        self.nota.setObjectName("fraco")
        self.nota.setWordWrap(True)
        v.addWidget(self.nota)
        self.andamento = QProgressBar()
        self.andamento.setRange(0, 0)
        self.andamento.hide()
        v.addWidget(self.andamento)
        h = QHBoxLayout()
        h.addStretch(1)
        self.b_nao = QPushButton("Cancelar")
        self.b_nao.clicked.connect(self.reject)
        self.b_sim = QPushButton("Assinar")
        self.b_sim.setObjectName("principal")
        self.b_sim.setDefault(True)
        self.b_sim.clicked.connect(self._escolher_destino)
        h.addWidget(self.b_nao)
        h.addWidget(self.b_sim)
        v.addLayout(h)
        self.acabou.connect(self._fim)
        self._previa()

    def _previa(self, *_):
        self.quadro.setEnabled(self.mostrar.isChecked())
        if not self.mostrar.isChecked():
            self.quadro.setPixmap(QPixmap())
            self.quadro.setText("Assinatura sem carimbo visível")
            return
        l, a = self.caixa[2] - self.caixa[0], self.caixa[3] - self.caixa[1]
        l, a = (a, l) if self.giro % 2 else (l, a)
        f = min(410 / l, 100 / a)
        img = QImage(round(l * f * 2), round(a * f * 2), QImage.Format.Format_RGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(f * 2, f * 2)
        desenhar(p, QRectF(0, 0, l, a), self.certs[self.lista.currentIndex()].nome, datetime.now().astimezone())
        p.end()
        img.setDevicePixelRatio(2)
        self.quadro.setPixmap(QPixmap.fromImage(img))

    def _escolher_destino(self):
        base = Path(self.caminho)
        nome, _ = QFileDialog.getSaveFileName(self, "Salvar o PDF assinado",
                                              str(base.with_name(base.stem + "_assinado.pdf")), "PDF (*.pdf)")
        if nome:
            self.assinar(nome if nome.lower().endswith(".pdf") else nome + ".pdf")

    def assinar(self, destino):
        aberto = getattr(self.parent(), "esta_aberto", lambda _: False)
        if aberto(destino):
            QMessageBox.warning(self, "JustiPDF", "Esse arquivo está aberto no JustiPDF. Escolha outro nome.")
            return
        self.destino = os.path.abspath(destino)
        c = self.certs[self.lista.currentIndex()]
        if c.pede_pin:
            c.pin, ok = QInputDialog.getText(self, "PIN do token", "PIN do token de %s:" % c.nome,
                                             QLineEdit.EchoMode.Password)
            if not ok or not c.pin:
                c.pin = None
                return
        preferencias.mudar(certificado=c.id)
        carimbo = None
        if self.mostrar.isChecked():
            d, carimbo = tempfile.mkstemp(suffix=".pdf")
            os.close(d)
            x0, y0, x1, y1 = self.caixa
            gravar_carimbo(carimbo, x1 - x0, y1 - y0, self.giro, c.nome, datetime.now().astimezone())
        self._ocupar(True)
        janela = int(self.winId())

        def rodar():
            erro = None
            try:
                assinatura.assinar_pdf(self.caminho, self.destino, c, self.doc.senha, self.pagina,
                                       self.caixa if carimbo else None, carimbo, janela)
            except assinatura.ErroAssinatura as e:
                erro = e
            except Exception as e:                      # nada pode deixar a janela presa
                erro = assinatura.ErroAssinatura("Não consegui assinar este PDF.\n\n%s: %s" % (type(e).__name__, e))
            finally:
                if carimbo:
                    try:
                        os.remove(carimbo)
                    except OSError:
                        pass
            self.acabou.emit(erro)
        threading.Thread(target=rodar, daemon=True).start()

    def _ocupar(self, sim):
        self.ocupado = sim
        self.andamento.setVisible(sim)
        for x in (self.lista, self.mostrar, self.b_sim, self.b_nao):
            x.setEnabled(not sim)
        pin = "Digite o PIN na janela do token. O JustiPDF não vê essa senha."
        self.nota.setText(("Assinando..." if self.certs[self.lista.currentIndex()].pede_pin else pin) if sim else
                          "O PDF original não muda. A assinatura vai para um arquivo novo.")

    def _fim(self, erro):
        self._ocupar(False)
        if erro is None:
            self.accept()
        elif not isinstance(erro, assinatura.Cancelada):
            QMessageBox.warning(self, "JustiPDF", str(erro))

    def reject(self):
        if not self.ocupado:
            super().reject()

    def closeEvent(self, e):
        e.ignore() if self.ocupado else super().closeEvent(e)
