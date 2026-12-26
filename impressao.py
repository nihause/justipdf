# -*- coding: utf-8 -*-
"""Impressão. Cada página é ajustada ao papel e virada sozinha quando for paisagem."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog, QPrinter
from PySide6.QtWidgets import QProgressDialog

from leitor import ErroPDF


def imprimir(janela, visor, nome):
    doc = visor.doc
    impressora = QPrinter(QPrinter.PrinterMode.HighResolution)
    impressora.setDocName(nome)
    d = QPrintDialog(impressora, janela)
    d.setOption(QAbstractPrintDialog.PrintDialogOption.PrintPageRange)
    d.setOption(QAbstractPrintDialog.PrintDialogOption.PrintCurrentPage)
    d.setMinMax(1, len(doc))
    if d.exec() != QPrintDialog.DialogCode.Accepted:
        return
    faixa = impressora.printRange()
    if faixa == QPrinter.PrintRange.PageRange and impressora.fromPage():
        paginas = range(impressora.fromPage() - 1, min(impressora.toPage() or len(doc), len(doc)))
    elif faixa == QPrinter.PrintRange.CurrentPage:
        paginas = range(visor.pagina, visor.pagina + 1)
    else:
        paginas = range(len(doc))
    if impressora.pageOrder() == QPrinter.PageOrder.LastPageFirst:
        paginas = paginas[::-1]
    andamento = QProgressDialog("Preparando a impressão...", "Cancelar", 0, len(paginas), janela)
    andamento.setWindowModality(Qt.WindowModality.WindowModal)
    andamento.setMinimumDuration(500)

    def passo(i):
        andamento.setValue(i)
        return not andamento.wasCanceled()
    enviar(doc, visor.giro, impressora, paginas, passo)
    andamento.setValue(len(paginas))


def enviar(doc, giro, impressora, paginas, passo=lambda i: True):
    p = QPainter()
    if not p.begin(impressora):
        raise ErroPDF("Não consegui usar a impressora.")
    try:
        folha = QRectF(p.viewport())
        dpi = min(300, impressora.resolution())
        for i, n in enumerate(paginas):
            if not passo(i):
                impressora.abort()
                return
            if i:
                impressora.newPage()
            l, a = doc.tamanhos[n]
            virar = giro
            if ((l > a) != bool(giro % 2)) != (folha.width() > folha.height()):
                virar = (giro + 1) % 4
            r = doc.pintar(n, dpi / 72, virar)
            if not r:
                raise ErroPDF("Não consegui preparar a página %d. A impressão parou nela." % (n + 1))
            img = QImage(r[0], r[1], r[2], r[3], QImage.Format.Format_RGB32)
            if virar % 2:
                l, a = a, l
            # Tamanho real, reduzindo só quando a página é maior que a área que a impressora alcança.
            f = min(impressora.resolution() / 72, folha.width() / l, folha.height() / a)
            alvo = QRectF(0, 0, l * f, a * f)
            alvo.moveCenter(folha.center())
            p.drawImage(alvo, img)
    finally:
        p.end()
