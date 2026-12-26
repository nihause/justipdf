# -*- coding: utf-8 -*-
"""Telas da atualização."""
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

import atualizador
import preferencias
import versao

INTERVALO = 6 * 3600


class _Fio(QObject):
    """Roda fora da tela e avisa por sinal, para a janela não travar."""
    veio = Signal(object)

    def rodar(self, funcao):
        threading.Thread(target=funcao, args=(self._mandar,), daemon=True).start()

    def _mandar(self, x):
        try:
            self.veio.emit(x)
        except RuntimeError:
            pass                                    # a janela já foi fechada


class Atualizar(QObject):
    """Procura sozinho ao abrir e a cada 6 horas. Só instala com o sim do usuário."""

    def __init__(self, janela):
        super().__init__(janela)
        self.janela, self.ocupado, self.quieto, self.barra = janela, False, True, None
        self.fio = _Fio(self)
        self.fio.veio.connect(self._veio)
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self.sozinho)

    def ligar(self):
        if atualizador.CONGELADO:                   # rodando pelas fontes quem atualiza é o git
            self.relogio.start(INTERVALO * 1000)
            QTimer.singleShot(4000, self.sozinho)

    def sozinho(self):
        c = preferencias.ler()
        if c.get("atualizar", True) and time.time() - float(c.get("procurou", 0)) >= INTERVALO:
            self.procurar(True)

    def procurar(self, quieto=False):
        if self.ocupado:
            return
        if not atualizador.CONGELADO:
            self._dizer("Esta cópia roda direto das fontes e não se atualiza sozinha. Instale o JustiPDF por %s "
                        "para receber as atualizações." % atualizador.PAGINA)
            return
        self.ocupado, self.quieto = True, quieto

        def f(mandar):
            try:
                mandar(("achou", atualizador.buscar()))
            except atualizador.ErroAtualizacao as e:
                mandar(("erro", str(e)))
            except Exception as e:                  # nunca deixar a busca presa em "ocupado"
                mandar(("erro", "Não consegui procurar atualizações: %s" % e))
        self.fio.rodar(f)

    def _dizer(self, texto):
        QMessageBox.information(self.janela, "JustiPDF", texto)

    def _veio(self, x):
        tipo, valor = x
        if tipo == "achou":
            if valor is not None and self.quieto and QApplication.activeModalWidget():
                self.ocupado = False                # não interrompe outra janela: fica para a próxima
                return
            preferencias.mudar(procurou=time.time())
            if valor is not None:
                self._perguntar(valor)
                return
            self.ocupado = False
            if not self.quieto:
                self._dizer("Você já está na versão mais nova, a %s." % versao.NOME_VERSAO)
        elif tipo == "baixou":
            self._fechar_barra()
            self._instalar(valor)
        else:
            self.ocupado = False
            self._fechar_barra()
            if valor and not self.quieto:
                QMessageBox.warning(self.janela, "JustiPDF", valor)

    def _fechar_barra(self):
        if self.barra is not None:
            self.barra.blockSignals(True)
            self.barra.close()
            self.barra.deleteLater()
            self.barra = None

    def _perguntar(self, nova):
        cx = QMessageBox(QMessageBox.Icon.Information, "JustiPDF",
                         "Há uma versão nova, a %s. A sua é a %s." % (nova["versao"], versao.NOME_VERSAO), parent=self.janela)
        cx.setTextFormat(Qt.TextFormat.PlainText)
        cx.setInformativeText((nova["notas"][:900] + "\n\n" if nova["notas"] else "") +
                              "O programa fecha, atualiza e abre de novo. Seus arquivos e configurações ficam como estão.")
        sim = cx.addButton("Atualizar agora", QMessageBox.ButtonRole.AcceptRole)
        cx.addButton("Depois", QMessageBox.ButtonRole.RejectRole)
        cx.exec()
        if cx.clickedButton() is not sim:
            self.ocupado = False
            return
        self.quieto = False
        self.barra = barra = QProgressDialog("Baixando a versão %s..." % nova["versao"], "Cancelar", 0, 100, self.janela)
        barra.setWindowTitle("JustiPDF")
        barra.setWindowModality(Qt.WindowModality.WindowModal)
        barra.setMinimumDuration(0)
        barra.setAutoClose(False)
        barra.setAutoReset(False)
        estado = {"feito": 0, "desistir": False}
        relogio = QTimer(barra)
        relogio.timeout.connect(lambda: barra.setValue(estado["feito"]))
        barra.canceled.connect(lambda: estado.update(desistir=True))
        relogio.start(150)
        barra.show()

        def andou(feito, total):
            estado["feito"] = min(100, feito * 100 // total) if total else 0
            return not estado["desistir"]

        def f(mandar):
            try:
                mandar(("baixou", atualizador.baixar(nova, andou)))
            except atualizador.ErroAtualizacao as e:
                mandar(("erro", str(e)))
            except Exception as e:
                mandar(("erro", "Não consegui baixar: %s" % e))
        self.fio.rodar(f)

    def _instalar(self, pacote):
        self.ocupado = False
        try:
            atualizador.aplicar(pacote)
        except (atualizador.ErroAtualizacao, OSError) as e:
            QMessageBox.warning(self.janela, "JustiPDF", str(e))
            return
        self.janela.close()                         # guarda a página em que cada leitura parou
        QApplication.exit(0)
