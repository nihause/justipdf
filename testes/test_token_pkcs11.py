# -*- coding: utf-8 -*-
"""Assinatura fora do Windows, com um token virtual (SoftHSM) e certificado fictício.

Precisa de JUSTIPDF_PKCS11 apontando para o libsofthsm2.so e do softhsm2-util no PATH.
"""
import os
import subprocess
import unittest
import warnings
from datetime import datetime, timedelta, timezone

from test_justipdf import ARQ, P

LIGADO = "softhsm" in os.environ.get("JUSTIPDF_PKCS11", "")
if LIGADO:
    (P / "tokens").mkdir()
    (P / "hsm.conf").write_text("directories.tokendir = %s\nobjectstore.backend = file\n" % (P / "tokens"))
    os.environ["SOFTHSM2_CONF"] = str(P / "hsm.conf")

import assinatura
import justipdf
import tela_assinar
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QInputDialog

NOME = "JOÃO DO TOKEN"


def carregar():
    import pkcs11
    from asn1crypto import pem
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID as N
    subprocess.run(["softhsm2-util", "--module", os.environ["JUSTIPDF_PKCS11"], "--init-token", "--free", "--label", "t", "--pin", "1234", "--so-pin", "5678"],
                   check=True, capture_output=True)
    ka, k = (rsa.generate_private_key(65537, 2048) for _ in range(2))
    ac = x509.Name([x509.NameAttribute(N.ORGANIZATION_NAME, "ICP-Brasil"), x509.NameAttribute(N.COMMON_NAME, "AC X")])
    eu = x509.Name([x509.NameAttribute(N.COMMON_NAME, NOME + ":00000000000")])
    agora = datetime.now(timezone.utc)

    def cert(titular, pub, e_ac, dias):
        return (x509.CertificateBuilder().subject_name(titular).issuer_name(ac).public_key(pub)
                .serial_number(x509.random_serial_number()).not_valid_before(agora - timedelta(30))
                .not_valid_after(agora + timedelta(dias))
                .add_extension(x509.BasicConstraints(e_ac, None), True)
                .add_extension(x509.KeyUsage(True, True, False, False, False, e_ac, e_ac, False, False), True)
                .sign(ka, hashes.SHA256()).public_bytes(serialization.Encoding.DER))
    pem_k = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    (P / "k.pem").write_bytes(pem_k)
    subprocess.run(["softhsm2-util", "--module", os.environ["JUSTIPDF_PKCS11"], "--import", str(P / "k.pem"), "--token", "t", "--label", "k", "--id", "01",
                    "--pin", "1234"], check=True, capture_output=True)
    token = pkcs11.lib(os.environ["JUSTIPDF_PKCS11"]).get_token(token_label="t")
    A, C = pkcs11.Attribute, pkcs11.ObjectClass.CERTIFICATE
    with token.open(rw=True, user_pin="1234") as s:
        for i, (nome, der) in enumerate((("ac", cert(ac, ka.public_key(), True, 90)),
                                         ("eu", cert(eu, k.public_key(), False, 9)),
                                         ("velho", cert(eu, k.public_key(), False, -1)))):
            from asn1crypto import x509 as ax
            s.create_object({A.CLASS: C, A.CERTIFICATE_TYPE: pkcs11.CertificateType.X_509, A.TOKEN: True,
                             A.PRIVATE: False, A.LABEL: nome, A.ID: b"\x01" if i else b"\x09", A.VALUE: der,
                             A.SUBJECT: ax.Certificate.load(der).subject.dump()})


@unittest.skipUnless(LIGADO, "precisa do SoftHSM")
class Token(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        warnings.simplefilter("ignore")
        carregar()

    def test_lista_so_o_que_serve(self):
        cs = assinatura.certificados()
        self.assertEqual([c.nome for c in cs], [NOME])      # sem a autoridade e sem o vencido
        self.assertEqual(len(cs[0].cadeia()), 1)

    def test_pin_errado_e_pin_esquecido(self):
        c, = assinatura.certificados()
        c.pin = "9999"
        with self.assertRaisesRegex(assinatura.ErroAssinatura, "PIN incorreto"):
            assinatura.assinar_pdf(str(ARQ), str(P / "e.pdf"), c)
        self.assertIsNone(c.pin)
        self.assertFalse((P / "e.pdf").exists())

    def test_pela_tela(self):
        j = justipdf.Janela()
        self.addCleanup(j.close)
        j.show()
        j.abrir(ARQ)
        certs = j._certificados()
        t = tela_assinar.Assinar(j, str(ARQ), j.visor.doc, 0, (100, 300, 310, 356), certs)
        real = QInputDialog.getText
        QInputDialog.getText = staticmethod(lambda *a: ("1234", True))
        self.addCleanup(setattr, QInputDialog, "getText", real)
        laco = QEventLoop()
        t.finished.connect(laco.quit)
        QTimer.singleShot(30000, laco.quit)
        t.show()
        t.assinar(str(P / "tok.pdf"))
        laco.exec()
        self.assertEqual(t.result(), 1)
        self.assertIsNone(certs[0].pin)
        from pyhanko.pdf_utils.reader import PdfFileReader
        with open(P / "tok.pdf", "rb") as f:
            s, = PdfFileReader(f).embedded_signatures
            self.assertEqual(len(list(s.other_embedded_certs)), 1)      # a cadeia foi junto


if __name__ == "__main__":
    unittest.main()
