# -*- coding: utf-8 -*-
"""Conferência do programa já empacotado:  JustiPDF --autoteste [arquivo de resultado]

Abre a janela, lê, desenha, separa página, assina com um certificado inventado na hora e confere a conexão segura.
Usa uma pasta de usuário provisória. Devolve 0 se tudo passou. Roda na montagem de cada versão, nos três sistemas.
"""
import os
import sys
import tempfile
import traceback
from pathlib import Path


def _pdf(caminho):
    """Duas páginas escritas à mão, com fonte que todo leitor de PDF já tem."""
    texto = "Autos 0001234-56.2025.8.16.0130, indenização".encode("cp1252")
    corpo = b"BT /F 14 Tf 60 760 Td (" + texto + b") Tj ET"
    pagina = b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 5 0 R/Resources<</Font<</F 6 0 R>>>>>>"
    objetos = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R 4 0 R]/Count 2>>", pagina, pagina,
               b"<</Length %d>>stream\n%s\nendstream" % (len(corpo), corpo),
               b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>"]
    saida, lugares = b"%PDF-1.4\n", []
    for n, o in enumerate(objetos, 1):
        lugares.append(len(saida))
        saida += b"%d 0 obj\n%s\nendobj\n" % (n, o)
    tabela = b"".join(b"%010d 00000 n \n" % x for x in lugares)
    caminho.write_bytes(saida + b"xref\n0 7\n0000000000 65535 f \n" + tabela +
                        b"trailer<</Size 7/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(saida))


def _certificado():
    """Inventado e só na memória. Não vale nada fora deste teste."""
    from datetime import datetime, timedelta, timezone

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding, rsa, utils
    from cryptography.x509.oid import NameOID

    import assinatura
    k = rsa.generate_private_key(65537, 2048)
    n, agora = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TESTE")]), datetime.now(timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(1)
         .not_valid_before(agora - timedelta(1)).not_valid_after(agora + timedelta(1))
         .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), True)
         .sign(k, hashes.SHA256()))

    class Inventado(assinatura.Certificado):
        def cadeia(self):
            return []

        def assinar(self, resumo, janela=0):
            return k.sign(resumo, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))
    return Inventado(c.public_bytes(serialization.Encoding.DER))


def _passos(casa):
    from PySide6.QtCore import QEventLoop, QLibraryInfo, QTimer, QTranslator

    import assinatura
    import justipdf as J
    import recentes
    J.ambiente()
    app = J.Programa(sys.argv[:1])
    J.preparar(app)
    j = J.Janela()
    j.show()
    a, uma, assinado = casa / "Petição de teste.pdf", casa / "uma.pdf", casa / "assinado.pdf"
    _pdf(a)
    yield "abre o PDF", j.abrir(str(a)) and len(j.visor.doc) == 2
    yield "abre em 110%", j.visor.zoom == 1.1
    espera = QEventLoop()                           # o desenho roda em segundo plano
    QTimer.singleShot(1500, espera.quit)
    espera.exec()
    yield "janela na tela", j.isVisible()
    doc = j.visor.doc
    yield "lê o texto", "indenização" in doc.texto(0)
    d = recentes.informacoes(str(a), 1)
    img = d.get("imagem")
    yield "ficha dos recentes", d.get("processo") == "0001234-56.2025.8.16.0130" and d.get("paginas") == 2
    yield "desenha a página", img is not None and len({img.pixel(x, y) for x in range(60, 400)
                                                       for y in range(80, 110)}) > 2
    doc.salvar_pagina(1, str(uma))
    yield "salva uma página", recentes.informacoes(str(uma)).get("paginas") == 1
    assinatura.assinar_pdf(str(a), str(assinado), _certificado(), None, 0, (50, 50, 250, 120), str(uma))
    yield "assina e confere", recentes.informacoes(str(assinado)).get("assinaturas") == 1
    import impressao
    yield "impressão", impressao.QPrinter() is not None
    if os.name == "nt":
        yield "certificados do Windows", isinstance(assinatura.certificados(), list)
    else:
        import token_pkcs11
        yield "autoridades da ICP-Brasil", (token_pkcs11.CADEIA / "icp_brasil.pem").is_file()
        if os.environ.get("JUSTIPDF_PKCS11"):
            lib = token_pkcs11.pkcs11.lib(os.environ["JUSTIPDF_PKCS11"])
            yield "fala com o programa do token", len(lib.get_slots()) > 0
    yield "ícones", not J.QIcon(str(J.visual.LOGO)).pixmap(32, 32).isNull()
    yield "tradução", QTranslator().load("qtbase_pt_BR", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    import urllib.error
    import urllib.request
    try:
        urllib.request.urlopen(urllib.request.Request("https://github.com", method="HEAD"), timeout=20)
        certo = True
    except urllib.error.HTTPError:
        certo = True                                # respondeu: o certificado foi aceito
    except urllib.error.URLError as e:
        certo = "CERTIFICATE" not in str(e).upper()  # sem internet não reprova, certificado sim
    yield "conexão segura", certo
    j.close()


def rodar(args):
    linhas, certo = [], True
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as casa:
        os.environ["HOME"] = os.environ["USERPROFILE"] = casa
        try:
            for nome, passou in _passos(Path(casa)):
                certo = certo and bool(passou)
                linhas.append("%s %s" % ("ok   " if passou else "FALHA", nome))
        except Exception:
            certo = False
            linhas.append("FALHA " + traceback.format_exc())
    texto = "\n".join(linhas) + "\n"
    if args:
        Path(args[0]).write_text(texto, encoding="utf-8")
    elif sys.stdout:
        sys.stdout.write(texto)
        sys.stdout.flush()
    return 0 if certo else 1
