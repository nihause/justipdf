# -*- coding: utf-8 -*-
"""Token no Linux (e, sem teste ainda, no Mac), pelo PKCS#11: a biblioteca que o programa do token instala.

Aqui o token não tem janela própria de PIN. O JustiPDF pergunta, entrega ao token e esquece logo em seguida.
"""
import glob
import os
from pathlib import Path

import pkcs11
from pkcs11 import Attribute, KeyType, Mechanism, ObjectClass
from pkcs11 import exceptions as ex

from assinatura import Cancelada, Certificado, ErroAssinatura

CADEIA = Path(__file__).resolve().parent / "cadeia"
PASTAS = ["/usr/lib", "/usr/lib64", "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu", "/usr/local/lib",
          "/usr/local/lib64"]
NOMES = ["libaetpkss.so*",                      # SafeSign
         "libeTPkcs11.so*", "libeToken.so*",    # SafeNet
         "libcastle.so*",                       # ePass
         "libaetpkss.dylib", "libeTPkcs11.dylib"]
SOLTOS = ["/usr/lib/watchdata/ICP/lib/libwdpkcs_icp.so", "/usr/lib/watchdata/lib/libwdpkcs.so",
          "/opt/watchdata/ICP/lib/libwdpkcs_icp.so", "/opt/watchdata/lib64/libwdpkcs.so",
          "/Library/OpenSC/lib/opensc-pkcs11.so"]
GERAL = ["opensc-pkcs11.so", "pkcs11/opensc-pkcs11.so"]     # genérico, por último

_abertas = {}
# Início fixo que o RSA PKCS#1 põe antes de um resumo SHA-256.
PREFIXO = bytes.fromhex("3031300d060960864801650304020105000420")


def bibliotecas():
    """JUSTIPDF_PKCS11 indica uma biblioteca fora dos lugares de costume."""
    dita = os.environ.get("JUSTIPDF_PKCS11")
    if dita:
        return [dita]
    achadas = [a for p in PASTAS for n in NOMES for a in sorted(glob.glob(os.path.join(p, n)))]
    achadas += [a for a in SOLTOS if os.path.exists(a)]
    achadas += [os.path.join(p, n) for p in PASTAS for n in GERAL if os.path.exists(os.path.join(p, n))]
    unicas = {}
    for a in achadas:
        unicas.setdefault(os.path.realpath(a), a)
    return list(unicas.values())


def _abrir(caminho):
    if caminho in _abertas:
        _abertas[caminho].reinitialize()        # enxerga o token ligado depois
    else:
        _abertas[caminho] = pkcs11.lib(caminho)
    return _abertas[caminho]


class CertificadoToken(Certificado):
    pede_pin = True

    def __init__(self, der, token, ident, outros):
        super().__init__(der)
        self.token, self.ident, self.outros = token, ident, outros
        self.pin = None

    def cadeia(self):
        """Autoridades acima deste: as gravadas no token e as que vêm com o programa."""
        from asn1crypto import pem, x509
        todas = list(self.outros)
        for a in sorted(CADEIA.glob("*.pem")):
            todas += [x509.Certificate.load(d) for _, _, d in pem.unarmor(a.read_bytes(), multiple=True)]
        saida, atual = [], self.cert
        while atual.issuer != atual.subject:
            atual = next((c for c in todas if c.subject == atual.issuer and c not in saida), None)
            if atual is None:
                break
            saida.append(atual)
        return saida

    def assinar(self, resumo, janela=0):
        if not self.pin:
            raise Cancelada("Assinatura cancelada.")
        try:
            with self.token.open(user_pin=self.pin) as s:
                chave = s.get_key(object_class=ObjectClass.PRIVATE_KEY, key_type=KeyType.RSA, id=self.ident)
                return bytes(chave.sign(PREFIXO + resumo, mechanism=Mechanism.RSA_PKCS))
        except (ex.PinIncorrect, ex.PinInvalid, ex.PinLenRange) as e:
            raise ErroAssinatura("PIN incorreto. Cuidado: o token bloqueia depois de algumas tentativas "
                                 "erradas.") from e
        except ex.PinLocked as e:
            raise ErroAssinatura("O token está bloqueado por excesso de tentativas. Será preciso o PUK para "
                                 "liberar.") from e
        except (ex.TokenNotPresent, ex.DeviceRemoved, ex.SlotIDInvalid, ex.TokenNotRecognised) as e:
            raise ErroAssinatura("Não encontrei o token. Conecte-o e tente de novo.") from e
        except ex.NoSuchKey as e:
            raise ErroAssinatura("O token não tem a chave deste certificado.") from e
        except ex.PKCS11Error as e:
            raise ErroAssinatura("O token não concluiu a assinatura.\n\n%s" % type(e).__name__) from e
        finally:
            self.pin = None


def certificados():
    libs = bibliotecas()
    if not libs:
        raise ErroAssinatura("Não encontrei o programa do token neste computador. Instale a versão para Linux do "
                             "programa dele (SafeSign, SafeNet ou outro).")
    saida, falha = [], None
    for caminho in libs:
        try:
            for token in _abrir(caminho).get_tokens():
                saida += _do_token(token)
        except (ex.PKCS11Error, RuntimeError, OSError) as e:
            falha = e
        if saida:                       # duas bibliotecas podem mostrar o mesmo token
            break
    if not saida and falha:
        raise ErroAssinatura("O programa do token não respondeu. Confira se o token está conectado.\n\n%s"
                             % (str(falha) or type(falha).__name__))
    return saida


def _do_token(token):
    from asn1crypto import x509
    autoridades, pessoais = [], []
    with token.open() as s:
        for o in s.get_objects({Attribute.CLASS: ObjectClass.CERTIFICATE}):
            try:
                der = bytes(o[Attribute.VALUE])
                c = x509.Certificate.load(der)
                autoridade = c.ca
            except (ValueError, KeyError, ex.PKCS11Error):
                continue
            autoridades.append(c) if autoridade else pessoais.append((der, bytes(o[Attribute.ID])))
    return [CertificadoToken(der, token, ident, autoridades) for der, ident in pessoais]
