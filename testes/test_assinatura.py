# -*- coding: utf-8 -*-
"""Assinatura com certificado fictício, só na memória. Não usa token nem o certificado de ninguém."""
import ctypes as ct
import hashlib
import sys
import unittest
import warnings
from ctypes import wintypes as w
from datetime import datetime, timedelta, timezone

from test_justipdf import ARQ, P      # prepara o Qt e o PDF de exemplo

import assinatura
import justipdf
import leitor
import preferencias
import tela_assinar
from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from pypdf import PdfReader, PdfWriter

NOME = "MARIA DA CONCEIÇÃO TESTE"


def ficticio():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID
    k = rsa.generate_private_key(65537, 2048)
    n = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, NOME + ":00000000000")])
    agora = datetime.now(timezone.utc)
    c = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key())
         .serial_number(1).not_valid_before(agora - timedelta(1)).not_valid_after(agora + timedelta(9))
         .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), True)
         .sign(k, hashes.SHA256()))
    pfx = pkcs12.serialize_key_and_certificates(b"t", k, c, None,
                                               serialization.BestAvailableEncryption(b"x"))
    b = ct.create_string_buffer(pfx, len(pfx))
    f = assinatura._f(assinatura.crypt32, "PFXImportCertStore", ct.c_void_p, ct.POINTER(assinatura._Blob),
                      w.LPCWSTR, w.DWORD)
    loja = f(ct.byref(assinatura._Blob(len(pfx), ct.addressof(b))), "x", 0x8000 | 0x200)   # sem gravar a chave
    assert loja, hex(ct.get_last_error())
    return assinatura.CertificadoWindows(assinatura._proximo(loja, None))


@unittest.skipUnless(sys.platform == "win32", "só no Windows")
class Assinatura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        warnings.simplefilter("ignore")
        # Chave que só existe na memória é achada pelo "cache" (1). A de token, que é o caso real, não usa isso.
        real = assinatura._pegar_chave
        assinatura._pegar_chave = lambda ctx, op, *r: real(ctx, op | 1, *r)
        cls.addClassCleanup(setattr, assinatura, "_pegar_chave", real)
        cls.c = ficticio()

    def validas(self, arq, senha=None):
        from pyhanko.pdf_utils.reader import PdfFileReader
        from pyhanko.sign.validation import validate_pdf_signature
        from pyhanko_certvalidator import ValidationContext
        with open(arq, "rb") as f:
            r = PdfFileReader(f, strict=False)
            if senha:
                r.decrypt(senha)
            v = [validate_pdf_signature(s, ValidationContext(trust_roots=[self.c.cert], allow_fetching=False))
                 for s in r.embedded_signatures]
        return [bool(e.intact and e.valid and e.bottom_line) for e in v]

    def assinar(self, origem, destino, n, area, senha=None):
        d = leitor.Leitor(origem, senha)
        caixa, giro = d.para_o_pdf(n, area)
        d.fechar()
        tela_assinar.gravar_carimbo(P / "c.pdf", caixa[2] - caixa[0], caixa[3] - caixa[1], giro, self.c.nome,
                                    datetime.now().astimezone())
        assinatura.assinar_pdf(str(origem), str(destino), self.c, senha, n, caixa, str(P / "c.pdf"))

    def test_carimbo_no_lugar_e_original_intacto(self):
        """Página normal, com o giro próprio da folha em cada sentido."""
        antes = ARQ.read_bytes()
        for giro in (0, 90, 180, 270):
            s = PdfWriter(clone_from=PdfReader(ARQ))
            s.pages[0].rotate(giro)
            s.write(P / "g.pdf")
            area = (100, 300, 310, 356)
            self.assinar(P / "g.pdf", P / "ga.pdf", 0, area)
            self.assertEqual(self.validas(P / "ga.pdf"), [True])
            a, b = leitor.Leitor(P / "g.pdf"), leitor.Leitor(P / "ga.pdf")
            ia, ib = (QImage(*d.pintar(0, 1), QImage.Format.Format_RGB32).copy() for d in (a, b))
            b.fechar(), a.fechar()
            dif = [(x, y) for y in range(ia.height()) for x in range(ia.width()) if ia.pixel(x, y) != ib.pixel(x, y)]
            self.assertGreater(len(dif), 300)
            self.assertTrue(all(98 <= x <= 312 and 298 <= y <= 358 for x, y in dif), giro)
            # A barra laranja fica à esquerda de quem lê: o carimbo está em pé.
            cor = ib.pixelColor(101, 328)
            self.assertTrue(cor.red() > 200 and cor.blue() < 120, (giro, cor.name()))
        self.assertEqual(ARQ.read_bytes(), antes)

    def test_pagina_salva_leva_o_carimbo(self):
        self.assinar(ARQ, P / "k.pdf", 0, (100, 300, 310, 356))
        a = leitor.Leitor(P / "k.pdf")
        a.salvar_pagina(0, P / "k1.pdf")
        b = leitor.Leitor(P / "k1.pdf")
        x, y = (QImage(*d.pintar(0, 1), QImage.Format.Format_RGB32).copy() for d in (a, b))
        a.fechar(), b.fechar()
        dif = sum(abs(x.pixelColor(i, j).lightness() - y.pixelColor(i, j).lightness()) > 60
                  for i in range(x.width()) for j in range(x.height()))
        self.assertLess(dif, 20)

    def test_segunda_assinatura_preserva_a_primeira(self):
        self.assinar(ARQ, P / "1.pdf", 0, (50, 300, 260, 356))
        self.assinar(P / "1.pdf", P / "2.pdf", 0, (300, 300, 510, 356))
        self.assertEqual(self.validas(P / "2.pdf"), [True, True])

    def test_invisivel_e_adulterado(self):
        assinatura.assinar_pdf(str(ARQ), str(P / "i.pdf"), self.c)
        self.assertEqual(self.validas(P / "i.pdf"), [True])
        b = bytearray((P / "i.pdf").read_bytes())
        b[b.index(b"obj") + 200] ^= 1
        (P / "x.pdf").write_bytes(b)
        self.assertNotEqual(self.validas(P / "x.pdf"), [True])

    def test_pdf_com_senha(self):
        s = PdfWriter(clone_from=PdfReader(ARQ))
        s.encrypt("abre", algorithm="RC4-128")
        s.write(P / "p.pdf")
        self.assinar(P / "p.pdf", P / "pa.pdf", 0, (50, 300, 260, 356), "abre")
        self.assertEqual(self.validas(P / "pa.pdf", "abre"), [True])

    def test_nao_grava_por_cima_nem_deixa_resto(self):
        with self.assertRaises(assinatura.ErroAssinatura):
            assinatura.assinar_pdf(str(ARQ), str(ARQ), self.c)

        class Falha:
            cert, nome = self.c.cert, NOME
            cadeia = staticmethod(lambda: [])
            assinar = staticmethod(lambda r, j: assinatura._falhar(0x8010006E))
        with self.assertRaises(assinatura.Cancelada):
            assinatura.assinar_pdf(str(ARQ), str(P / "nao.pdf"), Falha)
        self.assertFalse((P / "nao.pdf").exists())
        self.assertEqual(list(P.glob("justipdf_*")), [])

    def test_provedor_antigo(self):
        """O caminho do SafeSign, com uma chave temporária do CSP da Microsoft."""
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        a, H = assinatura.advapi, assinatura.H
        h, k, n = H(), H(), w.DWORD()
        self.assertTrue(a.CryptAcquireContextW(ct.byref(h), None, None, 24, 0xF0000000))
        self.assertTrue(a.CryptGenKey(h, 2, 2048 << 16, ct.byref(k)))
        a.CryptExportKey(k, H(0), 6, 0, None, ct.byref(n))
        b = ct.create_string_buffer(n.value)
        a.CryptExportKey(k, H(0), 6, 0, b, ct.byref(n))
        pub = rsa.RSAPublicNumbers(int.from_bytes(b.raw[16:20], "little"),
                                   int.from_bytes(b.raw[20:n.value], "little")).public_key()
        s = assinatura.pelo_antigo(h, 2, hashlib.sha256(b"teste").digest())
        pub.verify(s, b"teste", padding.PKCS1v15(), hashes.SHA256())        # erro se não conferir
        a.CryptDestroyKey(k)
        a.CryptReleaseContext(h, 0)

    def test_pela_tela(self):
        preferencias.mudar(recentes=[])
        j = justipdf.Janela()
        self.addCleanup(j.close)
        j._certificados = lambda: [self.c]
        j.show()
        j.abrir(ARQ)
        v = j.visor
        j.a_assinar.trigger()
        self.assertTrue(v.marcando and j.a_assinar.isChecked())
        QTest.keyClick(v, Qt.Key.Key_Escape)
        self.assertFalse(v.marcando or j.a_assinar.isChecked())
        j.a_assinar.trigger()
        v.marcou.disconnect()
        marcas = []
        v.marcou.connect(lambda n, a: marcas.append((n, a)))
        v.ajustar("inteira")
        r = v.retangulo(0)
        a, b = (QPoint(round(r.x() + r.width() * k), round(r.y() + r.height() * m)) for k, m in ((.2, .5), (.6, .6)))
        QTest.mousePress(v.viewport(), Qt.MouseButton.LeftButton, pos=a)
        QTest.mouseMove(v.viewport(), b)
        QTest.mouseRelease(v.viewport(), Qt.MouseButton.LeftButton, pos=b)
        (n, area), = marcas
        l, alt = v.doc.tamanhos[0]
        for x, y in zip(area, (l * .2, alt * .5, l * .6, alt * .6)):
            self.assertAlmostEqual(x, y, delta=2)
        t = tela_assinar.Assinar(j, str(ARQ), v.doc, n, area, [self.c])
        t.show()
        t.assinar(str(P / "tela.pdf"))
        laco, limite = QEventLoop(), QTimer(singleShot=True, interval=30000)
        limite.timeout.connect(laco.quit)
        t.finished.connect(laco.quit)
        limite.start()
        laco.exec()                         # o qWait não dá vez à linha que assina
        self.assertEqual(t.result(), 1)
        self.assertEqual(self.validas(P / "tela.pdf"), [True])


if __name__ == "__main__":
    unittest.main()
