# -*- coding: utf-8 -*-
"""JustiPDF: leitor de PDF leve, para Windows, Linux e Mac."""
import getpass
import os
import sys
from pathlib import Path

if __name__ == "__main__" and sys.argv[1:2] == ["--autoteste"]:     # antes dos outros, que já olham a pasta do usuário
    import autoteste
    os._exit(autoteste.rodar(sys.argv[2:]))

from PySide6.QtCore import QEvent, QLibraryInfo, QSize, Qt, QTranslator, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMainWindow, QMessageBox, QPushButton, QSlider, QSplitter, QStackedWidget,
                               QTabWidget, QToolButton, QVBoxLayout, QWidget)

import preferencias
import recentes
import telas_atualizar
import visual
from leitor import ErroPDF, Leitor, PrecisaSenha
from painel import Painel
from versao import NOME_VERSAO
from visor import Visor

CANAL = "JustiPDF-" + "".join(x for x in getpass.getuser() if x.isalnum())


class Documento(QSplitter):
    """Uma aba: painel lateral e a área de leitura."""

    def __init__(self, caminho, doc):
        super().__init__(Qt.Orientation.Horizontal)
        self.caminho = caminho
        self.visor = Visor(doc)
        self.painel = Painel(self.visor)
        self.addWidget(self.painel)
        self.addWidget(self.visor)
        self.setHandleWidth(1)
        self.setStretchFactor(1, 1)
        self.setSizes([210, 900])
        self.setCollapsible(1, False)


class Inicio(QWidget):
    """Tela sem documento."""

    def __init__(self, janela):
        super().__init__()
        self.setObjectName("inicio")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        meio = QVBoxLayout()
        marca = QLabel()
        marca.setPixmap(QIcon(str(visual.LOGO)).pixmap(QSize(72, 72)))
        titulo = QLabel("JustiPDF")
        titulo.setObjectName("titulo")
        dica = QLabel("Abra um PDF ou arraste o arquivo para cá.")
        dica.setObjectName("fraco")
        abrir = QPushButton("Abrir PDF")
        abrir.setObjectName("principal")
        abrir.clicked.connect(janela.escolher)
        for w in (marca, titulo, dica, abrir):
            meio.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
            meio.addSpacing(6)
        fora = QVBoxLayout(self)
        fora.addStretch(2)
        fora.addLayout(meio)
        fora.addStretch(3)


class Sobre(QDialog):
    def __init__(self, pai):
        super().__init__(pai)
        self.setWindowTitle("Sobre o JustiPDF")
        self.setFixedWidth(400)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 26, 28, 20)
        v.setSpacing(6)
        marca = QLabel()
        marca.setPixmap(QIcon(str(visual.LOGO)).pixmap(QSize(84, 84)))
        v.addWidget(marca, 0, Qt.AlignmentFlag.AlignHCenter)
        for texto, nome in (("JustiPDF", "sobre_nome"), ("Versão " + NOME_VERSAO, "fraco"), ("Leitor de PDF", ""),
                            ("Rodrigo Niehues Chagas", "sobre_autor"),
                            ('<a href="https://rodsoft.com.br" style="color:#3f82f0">rodsoft.com.br</a>', ""),
                            ("Feito com Python, Qt e PDFium.", "fraco")):
            r = QLabel(texto)
            r.setObjectName(nome)
            r.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            r.setOpenExternalLinks(True)
            v.addWidget(r)
        v.addSpacing(8)
        b = QPushButton("Fechar")
        b.clicked.connect(self.accept)
        v.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)


class Janela(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("JustiPDF")
        self.resize(1180, 820)
        self.setAcceptDrops(True)
        self.mostrar_painel = preferencias.ler().get("painel", True)
        self._acoes()
        self.abas = QTabWidget()
        self.abas.setDocumentMode(True)
        self.abas.setTabsClosable(True)
        self.abas.setMovable(True)
        self.abas.tabBar().setDrawBase(False)
        self.abas.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.abas.tabCloseRequested.connect(self.fechar)
        self.abas.currentChanged.connect(self._trocou)
        self.inicio = Inicio(self)
        self.pilha = QStackedWidget()
        self.pilha.addWidget(self.inicio)
        self.pilha.addWidget(self.abas)
        self.recentes = recentes.Pagina(visual.LOGO.with_suffix(".ico"))
        self.recentes.abrir.connect(self.abrir)
        self.recentes.pasta.connect(self.escolher)
        self.recentes.sair.connect(lambda: self.faixa.abrir("Início"))
        self.pilha.addWidget(self.recentes)
        corpo = QWidget()
        v = QVBoxLayout(corpo)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self._montar()
        v.addWidget(self.faixa)
        v.addWidget(self.pilha, 1)
        self.setCentralWidget(corpo)
        self.vestir()
        self._trocou()

    # ---- montagem
    def _acao(self, texto, funcao, icone=None, tecla=None, marca=False, curto=None):
        a = QAction(texto, self)
        a.triggered.connect(lambda *_: (self._sair_recentes() if a in self.do_documento else None, funcao()))
        a.setCheckable(marca)
        if tecla:
            teclas = tecla if isinstance(tecla, list) else [tecla]
            a.setShortcuts([QKeySequence(t) for t in teclas])
            a.setToolTip("%s (%s)" % (texto, a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)))
        if curto:                                   # nome que cabe embaixo do ícone
            a.setIconText(curto)
        if icone:
            a.setProperty("icone", icone)
            a.setIcon(visual.icone(icone))
        self.addAction(a)
        return a

    def _acoes(self):
        f, self.do_documento = self._acao, []
        self.a_abrir = f("Abrir", self.escolher, "abrir", "Ctrl+O")
        self.a_imprimir = f("Imprimir", self.imprimir, "imprimir", "Ctrl+P")
        self.a_pagina = f("Salvar esta página como", lambda: self.salvar_pagina(self.visor.pagina),
                          "salvar_pagina", "Ctrl+S", curto="Salvar página")
        self.a_assinar = f("Assinar com certificado digital", self.assinar, "assinar", "Ctrl+Shift+A", True, "Assinar")
        self.a_painel = f("Painel lateral", self.alternar_painel, "painel", "F4", True, "Painel")
        self.a_antes = f("Página anterior", lambda: self.visor.ir(self.visor.pagina - 1), "acima", "Ctrl+PgUp")
        self.a_depois = f("Próxima página", lambda: self.visor.ir(self.visor.pagina + 1), "abaixo", "Ctrl+PgDown")
        self.a_menos = f("Reduzir", lambda: self.visor.por_zoom(self.visor.zoom / 1.2), "menos", "Ctrl+-")
        self.a_mais = f("Ampliar", lambda: self.visor.por_zoom(self.visor.zoom * 1.2), "mais", ["Ctrl++", "Ctrl+="])
        self.a_real = f("Tamanho real", lambda: self.visor.por_zoom(1), None, "Ctrl+1", curto="100%")
        self.a_largura = f("Ajustar à largura", lambda: self.visor.ajustar("largura"), "largura", "Ctrl+2", True,
                           "Largura")
        self.a_inteira = f("Página inteira", lambda: self.visor.ajustar("inteira"), "inteira", "Ctrl+0", True,
                           "Inteira")
        self.a_girar = f("Girar", self.girar, "girar", "Ctrl+R")
        self.a_copiar = f("Copiar", lambda: self.visor.copiar(), None, "Ctrl+C")
        self.a_tudo = f("Selecionar tudo", lambda: self.visor.selecionar_tudo(), None, "Ctrl+A")
        self.a_buscar = f("Localizar", self.focar_busca, None, "Ctrl+F")
        self.a_seguinte = f("Próximo resultado", lambda: self.visor.outro_achado(1), "abaixo", "F3")
        self.a_previo = f("Resultado anterior", lambda: self.visor.outro_achado(-1), "acima", "Shift+F3")
        self.a_ir = f("Ir para a página", self.focar_pagina, None, "Ctrl+G")
        self.a_fechar = f("Fechar documento", lambda: self.fechar(self.abas.currentIndex()), "fechar", "Ctrl+W",
                          curto="Fechar")
        self.a_cheia = f("Tela cheia", self.tela_cheia, "cheia", "F11", True)
        self.a_padrao = f("Abrir PDF sempre no JustiPDF...", self.tornar_padrao, "padrao", curto="Leitor padrão")
        self.atualizacao = telas_atualizar.Atualizar(self)
        self.a_atualizar = f("Procurar versão nova", self.atualizacao.procurar, "atualizar", curto="Atualizar")
        self.a_sobre = f("Sobre", self.sobre, "sobre")
        self.a_recentes = f("Recentes", lambda: self.faixa.abrir("Recentes"), None, "Ctrl+Shift+O")
        self.a_recolher = f("Recolher ou mostrar os botões", self.recolher, "recolher", "Ctrl+F1", True)
        self.a_recolher.setChecked(bool(preferencias.ler().get("recolhida")))
        self.do_documento = [self.a_imprimir, self.a_pagina, self.a_assinar, self.a_painel, self.a_antes,
                             self.a_depois, self.a_menos, self.a_mais,
                             self.a_real, self.a_largura, self.a_inteira, self.a_girar, self.a_copiar, self.a_tudo,
                             self.a_buscar, self.a_seguinte, self.a_previo, self.a_ir, self.a_fechar]
        QShortcut(QKeySequence("Ctrl+Tab"), self, lambda: self._outra_aba(1))
        QShortcut(QKeySequence("Ctrl+Shift+Tab"), self, lambda: self._outra_aba(-1))

    def _montar(self):
        bt, linhas = visual.botao, visual.linhas
        self.campo_pagina = QLineEdit()
        self.campo_pagina.setFixedWidth(54)
        self.campo_pagina.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.campo_pagina.setAccessibleName("Página")
        self.campo_pagina.returnPressed.connect(self.ir_digitada)
        self.total = QLabel()
        self.total.setMinimumWidth(48)
        self.campo_zoom = QComboBox()
        self.campo_zoom.setEditable(True)
        self.campo_zoom.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.campo_zoom.addItems(["50%", "75%", "100%", "110%", "125%", "150%", "200%", "300%", "400%"])
        self.campo_zoom.setFixedWidth(84)
        self.campo_zoom.setAccessibleName("Zoom")
        self.campo_zoom.textActivated.connect(self.zoom_digitado)
        self.campo_zoom.lineEdit().returnPressed.connect(lambda: self.zoom_digitado(self.campo_zoom.currentText()))

        fx = self.faixa = visual.Faixa(visual.LOGO.with_suffix(".ico"))
        fx.aba("Arquivo", [
            ("Documento", linhas([bt(a, True) for a in (self.a_abrir, self.a_pagina, self.a_imprimir, self.a_fechar)])),
            ("Certificado digital", linhas([bt(self.a_assinar, True)])),
            ("Programa", linhas([bt(a, True) for a in (self.a_padrao, self.a_cheia, self.a_atualizar, self.a_sobre)]))])
        fx.aba("Recentes", [])                      # não tem botões: abre a tela inteira
        fx.aba("Início", [
            ("Documento", linhas([bt(a, True) for a in (self.a_abrir, self.a_pagina, self.a_imprimir)])),
            ("Página", linhas([bt(self.a_antes), self.campo_pagina, self.total, bt(self.a_depois)],
                              [bt(self.a_girar, texto=True)])),
            ("Zoom", linhas([bt(self.a_menos), self.campo_zoom, bt(self.a_mais)], [bt(self.a_real, texto=True)])),
            ("Exibição", linhas([bt(a, True) for a in (self.a_largura, self.a_inteira, self.a_painel,
                                                        self.a_cheia)]))])
        for nome, b in fx.abas.items():
            b.toggled.connect(lambda on, n=nome: on and self._guia(n))
            b.clicked.connect(lambda _=False, n=nome: n != "Recentes" and self.a_recolher.isChecked()
                              and self.a_recolher.trigger())

        self.contagem = QLabel()
        self.contagem.setObjectName("fraco")
        self.campo_busca = QLineEdit()
        self.campo_busca.setPlaceholderText("Localizar no documento")
        self.campo_busca.setClearButtonEnabled(True)
        self.campo_busca.setFixedWidth(220)
        self.campo_busca.returnPressed.connect(self.buscar)
        self.campo_busca.textChanged.connect(lambda t: self.buscar() if not t and self.visor else None)
        self.tema = visual.ChaveTema(visual.ESCURO)
        self.tema.toggled.connect(self.trocar_tema)
        # Botão avulso: ligado direto à ação, ele perderia o ícone branco a cada mudança dela.
        b = self.b_assinar = QToolButton()
        b.setObjectName("principal")
        b.setText("Assinar")
        b.setToolTip(self.a_assinar.toolTip())
        b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        b.setIconSize(QSize(20, 20))
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.clicked.connect(self.a_assinar.trigger)
        self.a_assinar.changed.connect(lambda: b.setEnabled(self.a_assinar.isEnabled()))
        for w in (self.contagem, self.campo_busca, bt(self.a_previo), bt(self.a_seguinte), 8, self.tema, 4,
                  bt(self.a_recolher), 4, self.b_assinar):
            fx.topo.addSpacing(w) if isinstance(w, int) else fx.topo.addWidget(w)

        self.situacao, self.aviso, self.pct = QLabel(), QLabel(), QLabel()
        self.regua = QSlider(Qt.Orientation.Horizontal)
        self.regua.setRange(30, 300)
        self.regua.setFixedWidth(130)
        self.regua.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.regua.setToolTip("Zoom (Ctrl + roda do mouse)")
        self.regua.valueChanged.connect(lambda z: self.visor and self.visor.por_zoom(z / 100))
        self.pct.setMinimumWidth(48)
        barra = self.statusBar()
        barra.addWidget(self.situacao)
        barra.addWidget(self.aviso, 1)
        barra.addPermanentWidget(self.regua)
        barra.addPermanentWidget(self.pct)
        fx.abrir("Início")

    def _guia(self, nome):
        """Recentes ocupa a tela inteira. As outras guias só trocam os botões."""
        rec = nome == "Recentes"
        self.faixa.pilha.setVisible(not rec and not self.a_recolher.isChecked())
        self.statusBar().setVisible(not rec and not self.isFullScreen())
        if rec:
            self.pilha.setCurrentWidget(self.recentes)
            self.recentes.encher()
            self.recentes.filtro.setFocus()
        else:
            self.pilha.setCurrentWidget(self.abas if self.visor else self.inicio)
            if self.visor:
                self.visor.setFocus()

    def _sair_recentes(self):
        if self.faixa.atual() == "Recentes":
            self.faixa.abrir("Início")

    def recolher(self):
        """Esconde a fila de botões, para sobrar mais página. Clicar numa guia traz de volta."""
        preferencias.mudar(recolhida=self.a_recolher.isChecked())
        self._guia(self.faixa.atual())

    def vestir(self):
        for a in self.actions():
            if a.property("icone"):
                a.setIcon(visual.icone(a.property("icone")))
        self.b_assinar.setIcon(visual.icone("assinar", "#ffffff"))
        self.setStyleSheet(visual.folha_de_estilo())
        for i in range(self.abas.count()):
            self.abas.widget(i).visor.viewport().update()

    # ---- documentos
    @property
    def visor(self):
        d = self.abas.currentWidget()
        return d.visor if d else None

    def escolher(self, pasta=None):
        d = self.abas.currentWidget()
        rec = preferencias.recentes()
        pasta = pasta or Path(d.caminho if d else rec[0]["arquivo"] if rec else Path.home() / "x").parent
        nomes, _ = QFileDialog.getOpenFileNames(self, "Abrir PDF", str(pasta), "PDF (*.pdf);;Todos os arquivos (*)")
        for n in nomes:
            self.abrir(n)

    def abrir(self, caminho):
        caminho = os.path.abspath(caminho)
        for i in range(self.abas.count()):
            if os.path.normcase(self.abas.widget(i).caminho) == os.path.normcase(caminho):
                self.abas.setCurrentIndex(i)
                self._sair_recentes()
                preferencias.lembrar(caminho)
                return True
        doc = self._ler(caminho)
        if not doc:
            return False
        antes = preferencias.onde_parou(caminho)
        d = Documento(caminho, doc)
        v = d.visor
        d.painel.setVisible(self.mostrar_painel)
        v.mudou_pagina.connect(self._mostrar_pagina)
        v.mudou_zoom.connect(self._mostrar_zoom)
        v.mudou_busca.connect(self._mostrar_busca)
        v.abrir_link.connect(self.abrir_link)
        v.marcou.connect(self._assinar_em)
        v.salvar_pagina.connect(self.salvar_pagina)
        v.desistiu.connect(self._mostrar_aviso)
        v.pintor.pronta.connect(lambda k, _: k[0] == "texto" and self._mostrar_aviso())
        i = self.abas.addTab(d, os.path.basename(caminho).replace("&", "&&"))
        self.abas.setTabToolTip(i, caminho)
        self.abas.setCurrentIndex(i)
        if self.faixa.atual() == "Recentes":
            self.faixa.abrir("Início")
        else:
            self.pilha.setCurrentWidget(self.abas)
        self._trocou()
        QApplication.processEvents()                # a tela precisa ter tamanho antes de voltar à página
        if isinstance(antes.get("pagina"), int):
            v.ir(antes["pagina"])
        preferencias.lembrar(caminho)
        v.setFocus()
        return True

    def _ler(self, caminho):
        senha, texto = None, "Este PDF pede senha:"
        while True:
            try:
                return Leitor(caminho, senha)
            except PrecisaSenha:
                senha, ok = QInputDialog.getText(self, os.path.basename(caminho), texto, QLineEdit.EchoMode.Password)
                if not ok:
                    return None
                texto = "Senha incorreta. Tente de novo:"
            except ErroPDF as e:
                QMessageBox.warning(self, "JustiPDF", "%s\n\n%s" % (e, caminho))
                return None

    def _lembrar(self, d):
        preferencias.anotar(d.caminho, pagina=d.visor.pagina)

    def fechar(self, i):
        d = self.abas.widget(i)
        if not d:
            return
        self._lembrar(d)
        d.visor.encerrar()
        self.abas.removeTab(i)
        d.deleteLater()

    def _outra_aba(self, passo):
        if self.abas.count():
            self.abas.setCurrentIndex((self.abas.currentIndex() + passo) % self.abas.count())

    def _trocou(self, *_):
        v = self.visor
        for a in self.do_documento:
            a.setEnabled(bool(v))
        for w in (self.campo_pagina, self.campo_zoom, self.campo_busca):
            w.setEnabled(bool(v))
        self.a_painel.setChecked(bool(v) and self.mostrar_painel)
        if v:
            self.setWindowTitle("%s, JustiPDF" % os.path.basename(self.abas.currentWidget().caminho))
            self.total.setText("de %d" % len(v.doc))
            self.campo_busca.blockSignals(True)
            self.campo_busca.setText(v.termo)
            self.campo_busca.blockSignals(False)
            self._mostrar_pagina(v.pagina)
            self._mostrar_zoom()
            v.setFocus()
        else:
            self.setWindowTitle("JustiPDF")
            self.total.clear()
            self.campo_pagina.clear()
            self.campo_zoom.setEditText("")
            self.a_largura.setChecked(False)
            self.a_inteira.setChecked(False)
            self.campo_busca.clear()
            self.situacao.clear()
            if preferencias.recentes():
                self.faixa.abrir("Recentes")
            if self.faixa.atual() != "Recentes":
                self.pilha.setCurrentWidget(self.inicio)
            else:
                self.recentes.encher()
        self.regua.setVisible(bool(v))
        self.pct.setVisible(bool(v))
        self._mostrar_busca()

    # ---- barra
    def _mostrar_pagina(self, _=0):
        v = self.visor
        if v:
            self.campo_pagina.setText(str(v.pagina + 1))
            self.situacao.setText("Página %d de %d" % (v.pagina + 1, len(v.doc)))
            self.a_antes.setEnabled(v.pagina > 0)
            self.a_depois.setEnabled(v.pagina < len(v.doc) - 1)
        self._mostrar_aviso()

    def _mostrar_zoom(self):
        v = self.visor
        if v:
            z = round(v.zoom * 100)
            self.campo_zoom.setEditText("%d%%" % z)
            self.pct.setText("%d%%" % z)
            self.regua.blockSignals(True)
            self.regua.setValue(z)
            self.regua.blockSignals(False)
            self.a_largura.setChecked(v.ajuste == "largura")
            self.a_inteira.setChecked(v.ajuste == "inteira")

    def _mostrar_aviso(self):
        v = self.visor
        self.a_assinar.setChecked(bool(v and v.marcando))
        if v and v.marcando:
            self.aviso.clear()                      # a instrução aparece sobre a página
            return
        pg = v.doc.na_memoria(v.pagina) if v else None
        digitalizada = pg is not None and not pg.texto.strip()
        self.aviso.setText("Página sem texto" if digitalizada else "")
        self.aviso.setToolTip("Esta página é só imagem. Não dá para selecionar nem localizar texto nela."
                              if digitalizada else "")

    def _mostrar_busca(self):
        v = self.visor
        t = ""
        if v and len(v.termo.strip()) == 1:
            t = "Digite ao menos 2 letras"
        elif v and v.termo.strip():
            n = len(v.achados)
            t = "%d de %d" % (v.foco + 1, n) if n else "Procurando..." if v.buscando else "Nada encontrado"
            if n and v.buscando:
                t += "+"
        self.contagem.setText(t)
        for a in (self.a_previo, self.a_seguinte):
            a.setEnabled(bool(v and v.achados))

    def ir_digitada(self):
        v = self.visor
        try:
            v.ir(int(self.campo_pagina.text()) - 1)
        except ValueError:
            pass
        self._mostrar_pagina()
        v.setFocus()

    def zoom_digitado(self, texto):
        v = self.visor
        try:
            z = float(texto.replace("%", "").replace(",", ".").strip()) / 100
            if 0 < z < 1000:
                v.por_zoom(z)
        except ValueError:
            pass
        self._mostrar_zoom()
        v.setFocus()

    def focar_busca(self):
        v = self.visor
        if v.tem_selecao():
            t = " ".join(v.texto_selecionado().split()) if v.ancora[0] == v.ponta[0] else ""
            if 1 < len(t) <= 80:
                self.campo_busca.setText(t)
        self.campo_busca.setFocus()
        self.campo_busca.selectAll()

    def focar_pagina(self):
        self.campo_pagina.setFocus()
        self.campo_pagina.selectAll()

    def buscar(self):
        v, t = self.visor, self.campo_busca.text()
        if t == v.termo and t:
            v.outro_achado(1)
        else:
            v.buscar(t)

    def girar(self):
        self.visor.girar()
        self.abas.currentWidget().painel.minis.refazer()

    def alternar_painel(self):
        self.mostrar_painel = self.a_painel.isChecked()
        preferencias.mudar(painel=self.mostrar_painel)
        for i in range(self.abas.count()):
            self.abas.widget(i).painel.setVisible(self.mostrar_painel)

    def salvar_pagina(self, n):
        d = self.abas.currentWidget()
        base = Path(d.caminho)
        nome, _ = QFileDialog.getSaveFileName(self, "Salvar a página %d como" % (n + 1), str(
            base.with_name("%s_pagina_%d.pdf" % (base.stem, n + 1))), "PDF (*.pdf)")
        if not nome:
            return
        nome = nome if nome.lower().endswith(".pdf") else nome + ".pdf"
        try:
            if self.esta_aberto(nome):
                raise ErroPDF("Esse arquivo está aberto no JustiPDF. Escolha outro nome.")
            d.visor.doc.salvar_pagina(n, nome)
        except ErroPDF as e:
            QMessageBox.warning(self, "JustiPDF", str(e))
            return
        QMessageBox.information(self, "JustiPDF", "Página %d salva em:\n\n%s" % (n + 1, os.path.abspath(nome)))

    def imprimir(self):
        import impressao                            # só carrega quando alguém imprime
        try:
            impressao.imprimir(self, self.visor, os.path.basename(self.abas.currentWidget().caminho))
        except ErroPDF as e:
            QMessageBox.warning(self, "JustiPDF", str(e))

    def esta_aberto(self, caminho):
        alvo = os.path.normcase(os.path.abspath(caminho))
        return any(os.path.normcase(self.abas.widget(i).caminho) == alvo for i in range(self.abas.count()))

    def _certificados(self):
        """Só carrega o que é de assinatura quando alguém vai assinar."""
        try:
            import assinatura
            certs = assinatura.certificados()
            if not certs:
                raise assinatura.ErroAssinatura(
                    "Não encontrei certificado ICP-Brasil no prazo. Conecte o token, espere alguns segundos e tente "
                    "de novo. O programa do token (SafeSign, SafeNet ou outro) precisa estar instalado.")
            return certs
        except ImportError:
            QMessageBox.warning(self, "JustiPDF", "Falta o componente de assinatura. Abra uma vez pelo JustiPDF.bat "
                                                  "ou justipdf.sh, que ele instala.")
        except assinatura.ErroAssinatura as e:
            QMessageBox.information(self, "JustiPDF", str(e))
        return None

    def assinar(self):
        v = self.visor
        v.marcar_lugar(not v.marcando and bool(self._certificados()))
        self._mostrar_aviso()
        v.setFocus()

    def _assinar_em(self, pagina, area):
        self._mostrar_aviso()
        certs = self._certificados()
        if not certs:
            return
        from tela_assinar import Assinar
        d = self.abas.currentWidget()
        t = Assinar(self, d.caminho, d.visor.doc, pagina, area, certs)
        if t.exec() == QDialog.DialogCode.Accepted and self.abrir(t.destino):
            self.visor.ir(pagina)
            QMessageBox.information(self, "JustiPDF", "PDF assinado e conferido. O arquivo novo está aberto:\n\n"
                                    + t.destino)

    def abrir_link(self, endereco):
        u = QUrl(endereco)
        if u.scheme().lower() not in ("http", "https", "mailto"):
            QMessageBox.information(self, "JustiPDF", "Por segurança, este tipo de link não é aberto:\n\n" + endereco)
            return
        m = QMessageBox(QMessageBox.Icon.Question, "Abrir link", "O documento quer abrir este endereço:",
                        QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Cancel, self)
        m.setTextFormat(Qt.TextFormat.PlainText)
        m.setInformativeText(u.toDisplayString())
        if m.exec() == QMessageBox.StandardButton.Open:
            QDesktopServices.openUrl(u)

    def tela_cheia(self):
        if self.isFullScreen():
            self.showMaximized() if self.maximizada else self.showNormal()
        else:
            self.maximizada = self.isMaximized()
            self.showFullScreen()
        self.a_cheia.setChecked(self.isFullScreen())
        self.faixa.setVisible(not self.isFullScreen())
        self.statusBar().setVisible(not self.isFullScreen())
        self.abas.tabBar().setVisible(not self.isFullScreen())

    def trocar_tema(self, escuro):
        aplicar_tema(escuro)
        preferencias.mudar(tema="escuro" if visual.ESCURO else "claro")
        self.vestir()

    def tornar_padrao(self):
        import registro
        try:
            QMessageBox.information(self, "JustiPDF", registro.registrar())
        except Exception as e:
            QMessageBox.warning(self, "JustiPDF", "Não consegui registrar o programa.\n\n%s" % e)

    def sobre(self):
        Sobre(self).exec()

    # ---- janela
    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            if self.isFullScreen():
                self.tela_cheia()
            elif self.visor:
                self.visor.setFocus()
        super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self.abrir(u.toLocalFile())

    def trazer_para_frente(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        for i in range(self.abas.count()):
            d = self.abas.widget(i)
            self._lembrar(d)
            d.visor.encerrar()
        e.accept()


def aplicar_tema(escuro):
    visual.ESCURO = bool(escuro)
    QApplication.styleHints().setColorScheme(Qt.ColorScheme.Dark if escuro else Qt.ColorScheme.Light)


def entregar(arquivos):
    """Se já existe um JustiPDF aberto, manda os arquivos para ele, que abre em novas abas."""
    s = QLocalSocket()
    s.connectToServer(CANAL)
    if not s.waitForConnected(300):
        return False
    if os.name == "nt":                             # permite à outra janela vir para a frente
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
    s.write("\n".join(arquivos).encode("utf-8") + b"\0")
    return s.waitForBytesWritten(2000) and (s.waitForDisconnected(5000) or True)


def atender(janela):
    servidor = QLocalServer(janela)
    servidor.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not servidor.listen(CANAL):
        QLocalServer.removeServer(CANAL)            # sobra de um fechamento forçado, no Linux e no Mac
        servidor.listen(CANAL)

    def chegou():
        s = servidor.nextPendingConnection()
        dados = bytearray()

        def ler():
            dados.extend(s.readAll().data())
            if dados.endswith(b"\0"):
                nomes = [x for x in dados[:-1].decode("utf-8", "replace").split("\n") if x]
                dados.clear()
                s.disconnectFromServer()
                janela.trazer_para_frente()
                for n in nomes:
                    janela.abrir(n)
        s.readyRead.connect(ler)
        s.disconnected.connect(s.deleteLater)
        ler()
    servidor.newConnection.connect(chegou)


def preparar(app):
    app.setApplicationName("JustiPDF")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(str(visual.LOGO.with_suffix(".ico"))))    # tem desenho próprio para cada tamanho
    app.setDesktopFileName("justipdf")
    if os.name == "nt":                             # sem isto a barra de tarefas mostra o ícone do Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Niehues.JustiPDF")
    tradutor = QTranslator(app)
    if tradutor.load("qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(tradutor)
    aplicar_tema(preferencias.ler().get("tema") == "escuro")


class Programa(QApplication):
    """No Mac o arquivo clicado chega por evento, e não na linha de comando."""
    janela = None

    def __init__(self, args):
        super().__init__(args)
        self.pedidos = []

    def event(self, e):
        if e.type() == QEvent.Type.FileOpen and e.file():
            self.janela.abrir(e.file()) if self.janela else self.pedidos.append(e.file())
            return True
        return super().event(e)


def ambiente():
    """Acertos do programa empacotado no Linux e no Mac."""
    if not getattr(sys, "frozen", False) or os.name == "nt":
        return
    antes = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if antes is None:                               # senão o navegador e as pastas abrem com as nossas bibliotecas
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = antes
    if "SSL_CERT_FILE" not in os.environ:
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()


def main():
    ambiente()
    if sys.argv[1:2] == ["--versao"]:
        print(NOME_VERSAO)
        return 0
    app = Programa(sys.argv)
    arquivos = [os.path.abspath(a) for a in sys.argv[1:]]
    if entregar(arquivos):
        return 0
    preparar(app)
    j = Janela()
    atender(j)
    j.show()
    app.processEvents()                             # no Mac é aqui que chega o arquivo clicado
    app.janela = j
    for a in arquivos + app.pedidos:
        j.abrir(a)
    j.atualizacao.ligar()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
