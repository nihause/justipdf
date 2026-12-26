# -*- coding: utf-8 -*-
"""Assinatura digital com o token. No Windows, pelos certificados do sistema. Fora dele, por token_pkcs11.py.

No Windows quem pede o PIN é o programa do token: o JustiPDF não vê, não pede e não guarda a senha.
O resultado (PAdES) vai sempre para um arquivo novo, e as assinaturas que já existiam continuam valendo.
"""
import ctypes as ct
import hashlib
import os
import sys
import tempfile
import warnings
from ctypes import wintypes as w
from datetime import datetime, timezone

WINDOWS = sys.platform == "win32"


class ErroAssinatura(Exception):
    pass


class Cancelada(ErroAssinatura):
    pass


class _Blob(ct.Structure):
    _fields_ = [("tam", w.DWORD), ("dados", ct.c_void_p)]


class _Contexto(ct.Structure):
    _fields_ = [("tipo", w.DWORD), ("der", ct.c_void_p), ("tam", w.DWORD), ("info", ct.c_void_p),
                ("loja", ct.c_void_p)]


class _Elemento(ct.Structure):
    _fields_ = [("tam", w.DWORD), ("cert", ct.POINTER(_Contexto))]       # o resto não interessa


class _Cadeia(ct.Structure):
    _fields_ = [("tam", w.DWORD), ("erro", w.DWORD), ("situacao", w.DWORD), ("total", w.DWORD),
                ("itens", ct.POINTER(ct.POINTER(_Elemento)))]


class _Cadeias(ct.Structure):
    _fields_ = [("tam", w.DWORD), ("erro", w.DWORD), ("situacao", w.DWORD), ("total", w.DWORD),
                ("cadeias", ct.POINTER(ct.POINTER(_Cadeia)))]


class _Uso(ct.Structure):
    _fields_ = [("tam", w.DWORD), ("tipo", w.DWORD), ("n", w.DWORD), ("oids", ct.c_void_p)]


class _Pkcs1(ct.Structure):
    _fields_ = [("algoritmo", w.LPCWSTR)]


if WINDOWS:
    H = ct.c_size_t                     # HCRYPTPROV, HCRYPTHASH e NCRYPT_KEY_HANDLE
    PC = ct.POINTER(_Contexto)
    crypt32 = ct.WinDLL("crypt32", use_last_error=True)
    advapi = ct.WinDLL("advapi32", use_last_error=True)
    ncrypt = ct.WinDLL("ncrypt")

    def _f(dll, nome, volta, *args):
        f = getattr(dll, nome)
        f.restype, f.argtypes = volta, args
        return f
    _abrir_loja = _f(crypt32, "CertOpenSystemStoreW", ct.c_void_p, H, w.LPCWSTR)
    _fechar_loja = _f(crypt32, "CertCloseStore", w.BOOL, ct.c_void_p, w.DWORD)
    _proximo = _f(crypt32, "CertEnumCertificatesInStore", PC, ct.c_void_p, PC)
    _duplicar = _f(crypt32, "CertDuplicateCertificateContext", PC, PC)
    _propriedade = _f(crypt32, "CertGetCertificateContextProperty", w.BOOL, PC, w.DWORD, ct.c_void_p,
                      ct.POINTER(w.DWORD))
    _pegar_chave = _f(crypt32, "CryptAcquireCertificatePrivateKey", w.BOOL, PC, w.DWORD, ct.c_void_p,
                      ct.POINTER(H), ct.POINTER(w.DWORD), ct.POINTER(w.BOOL))
    _montar_cadeia = _f(crypt32, "CertGetCertificateChain", w.BOOL, ct.c_void_p, PC, ct.c_void_p, ct.c_void_p,
                        ct.POINTER(_Uso), w.DWORD, ct.c_void_p, ct.POINTER(ct.POINTER(_Cadeias)))
    _soltar_cadeia = _f(crypt32, "CertFreeCertificateChain", None, ct.POINTER(_Cadeias))
    _param = _f(advapi, "CryptSetProvParam", w.BOOL, H, w.DWORD, ct.c_void_p, w.DWORD)
    _criar_hash = _f(advapi, "CryptCreateHash", w.BOOL, H, w.UINT, H, w.DWORD, ct.POINTER(H))
    _por_hash = _f(advapi, "CryptSetHashParam", w.BOOL, H, w.DWORD, ct.c_char_p, w.DWORD)
    _assinar_hash = _f(advapi, "CryptSignHashW", w.BOOL, H, w.DWORD, w.LPCWSTR, w.DWORD, ct.c_char_p,
                       ct.POINTER(w.DWORD))
    _soltar_hash = _f(advapi, "CryptDestroyHash", w.BOOL, H)
    _soltar_provedor = _f(advapi, "CryptReleaseContext", w.BOOL, H, w.DWORD)
    _n_assinar = _f(ncrypt, "NCryptSignHash", ct.c_ulong, H, ct.POINTER(_Pkcs1), ct.c_char_p, w.DWORD,
                    ct.c_char_p, w.DWORD, ct.POINTER(w.DWORD), w.DWORD)
    _n_param = _f(ncrypt, "NCryptSetProperty", ct.c_ulong, H, w.LPCWSTR, ct.c_void_p, w.DWORD, w.DWORD)
    _n_soltar = _f(ncrypt, "NCryptFreeObject", ct.c_ulong, H)

MENSAGENS = {
    0x8010006B: "PIN incorreto. Cuidado: o token bloqueia depois de algumas tentativas erradas.",
    0x8010006C: "O token está bloqueado por excesso de tentativas. Será preciso o PUK para liberar.",
    0x80100069: "O token foi retirado. Conecte-o e tente de novo.",
    0x8010000C: "Não encontrei o token. Conecte-o e tente de novo.",
    0x80100017: "Não encontrei a leitora do token. Conecte-o e tente de novo.",
    0x8010002E: "Não encontrei a leitora do token. Conecte-o e tente de novo.",
    0x80090016: "O token deste certificado não está conectado.",
    0x80090019: "O token deste certificado não está conectado.",
    0x8009000D: "O token deste certificado não está conectado.",
}


def _falhar(codigo):
    codigo &= 0xFFFFFFFF
    if codigo in (0x8010006E, 0x80090036, 0x800704C7, 1223):
        raise Cancelada("Assinatura cancelada.")
    raise ErroAssinatura(MENSAGENS.get(codigo, "O token não concluiu a assinatura. Confira se ele está conectado e "
                                               "se é o do certificado escolhido.") + "\n\nCódigo %08X" % codigo)


def _der(ctx):
    return ct.string_at(ctx.contents.der, ctx.contents.tam)


class Certificado:
    """O que é igual em qualquer sistema. Quem herda diz como assinar e quais são as autoridades acima."""
    pede_pin = False                    # se o JustiPDF precisa perguntar o PIN

    def __init__(self, der):
        from asn1crypto import x509
        self.cert = x509.Certificate.load(der)
        self.id = hashlib.sha256(der).hexdigest()
        titular = self.cert.subject.native
        nome = titular.get("common_name") or "Sem nome"
        nome = nome if isinstance(nome, str) else nome[0]
        self.nome = nome.split(":")[0].strip()          # na ICP-Brasil vem NOME:CPF
        emissor = self.cert.issuer.native
        self.icp_brasil = emissor.get("organization_name") == "ICP-Brasil"
        self.inicio, self.fim = self.cert.not_valid_before, self.cert.not_valid_after

    @property
    def no_prazo(self):
        return self.inicio <= datetime.now(timezone.utc) <= self.fim

    @property
    def serve(self):
        return self.icp_brasil and self.no_prazo and self.cert.public_key.algorithm == "rsa"


class CertificadoWindows(Certificado):
    def __init__(self, ctx):
        super().__init__(_der(ctx))
        self.ctx = _duplicar(ctx)

    def cadeia(self):
        """Certificados das autoridades acima deste, do próprio Windows, sem ir à internet."""
        from asn1crypto import x509
        uso, saida = _Uso(ct.sizeof(_Uso), 0, 0, None), []       # CERT_CHAIN_PARA mínimo
        c = ct.POINTER(_Cadeias)()
        if _montar_cadeia(None, self.ctx, None, None, ct.byref(uso), 0x4, None, ct.byref(c)):
            try:
                if c.contents.total:
                    linha = c.contents.cadeias[0].contents
                    saida = [x509.Certificate.load(_der(linha.itens[i].contents.cert))
                             for i in range(1, linha.total)]
            finally:
                _soltar_cadeia(c)
        return saida

    def assinar(self, resumo, janela=0):
        """Assina um SHA-256 com a chave do token. É aqui que aparece a janela do PIN."""
        dono = w.HWND(janela)
        if janela:
            _param(0, 1, ct.byref(dono), 0)              # PP_CLIENT_HWND, a janela do PIN fica na frente
        chave, tipo, soltar = H(), w.DWORD(), w.BOOL()
        # Aceita chave do modelo antigo (CSP, caso do SafeSign) e do novo (CNG).
        if not _pegar_chave(self.ctx, 0x00010000, None, ct.byref(chave), ct.byref(tipo), ct.byref(soltar)):
            _falhar(ct.get_last_error())
        try:
            if tipo.value == 0xFFFFFFFF:
                return self._pelo_novo(chave, resumo, dono if janela else None)
            return pelo_antigo(chave, tipo.value, resumo)
        finally:
            if soltar.value:
                _n_soltar(chave) if tipo.value == 0xFFFFFFFF else _soltar_provedor(chave, 0)

    @staticmethod
    def _pelo_novo(chave, resumo, dono):
        if dono:
            _n_param(chave, "HWND Handle", ct.byref(dono), ct.sizeof(dono), 0)
        pad, n = _Pkcs1("SHA256"), w.DWORD()
        r = _n_assinar(chave, ct.byref(pad), resumo, len(resumo), None, 0, ct.byref(n), 2)
        if r:
            _falhar(r)
        b = ct.create_string_buffer(n.value)
        r = _n_assinar(chave, ct.byref(pad), resumo, len(resumo), b, n.value, ct.byref(n), 2)
        if r:
            _falhar(r)
        return b.raw[:n.value]


def pelo_antigo(provedor, tipo, resumo):
    h, n = H(), w.DWORD()
    if not _criar_hash(provedor, 0x800C, 0, 0, ct.byref(h)):             # CALG_SHA_256
        _falhar(ct.get_last_error())
    try:
        if not _por_hash(h, 2, resumo, 0):                               # HP_HASHVAL
            _falhar(ct.get_last_error())
        if not _assinar_hash(h, tipo, None, 0, None, ct.byref(n)):
            _falhar(ct.get_last_error())
        b = ct.create_string_buffer(n.value)
        if not _assinar_hash(h, tipo, None, 0, b, ct.byref(n)):
            _falhar(ct.get_last_error())
        return b.raw[:n.value][::-1]                                     # o CSP entrega de trás para a frente
    finally:
        _soltar_hash(h)


def certificados():
    """Certificados ICP-Brasil no prazo e com chave."""
    if WINDOWS:
        todos = _do_windows()
    else:
        import token_pkcs11
        todos = token_pkcs11.certificados()
    return sorted((c for c in todos if c.serve), key=lambda c: (c.nome, -c.fim.timestamp()))


def _do_windows():
    """O do token aparece depois de conectado uma vez, e continua na lista mesmo sem ele."""
    loja, saida, ctx = _abrir_loja(0, "MY"), [], None
    if not loja:
        return []
    try:
        ctx = _proximo(loja, None)
        while ctx:
            tam = w.DWORD()
            if _propriedade(ctx, 2, None, ct.byref(tam)):                # CERT_KEY_PROV_INFO_PROP_ID
                try:
                    saida.append(CertificadoWindows(ctx))
                except ValueError:
                    pass                                                 # certificado malformado não atrapalha
            ctx = _proximo(loja, ctx)
    finally:
        _fechar_loja(loja, 0)
    return saida


def assinar_pdf(origem, destino, certificado, senha=None, pagina=0, caixa=None, carimbo=None, janela=0):
    """caixa: (x0, y0, x1, y1) na medida do PDF. carimbo: PDF de uma página com o desenho. Sem eles, é invisível."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
        from pyhanko.pdf_utils.layout import AxisAlignment, Margins, SimpleBoxLayoutRule
        from pyhanko.pdf_utils.misc import PdfError
        from pyhanko.sign import fields, signers
        from pyhanko.sign.general import SigningError
        from pyhanko.stamp import StaticStampStyle
        from pyhanko_certvalidator.registry import SimpleCertificateStore
        from asn1crypto import algos

    if os.path.normcase(os.path.realpath(origem)) == os.path.normcase(os.path.realpath(destino)):
        raise ErroAssinatura("Escolha outro nome. O original nunca é alterado.")

    class Token(signers.Signer):
        async def async_sign_raw(self, data, digest_algorithm, dry_run=False):
            if dry_run:
                return bytes(certificado.cert.public_key.byte_size)
            return certificado.assinar(hashlib.sha256(data).digest(), janela)

    loja = SimpleCertificateStore()
    loja.register_multiple(certificado.cadeia())
    token = Token(signing_cert=certificado.cert, cert_registry=loja,
                  signature_mechanism=algos.SignedDigestAlgorithm({"algorithm": "sha256_rsa"}))
    pasta = os.path.dirname(os.path.abspath(destino))
    tmp = None
    try:
        with open(origem, "rb") as f:
            pdf = IncrementalPdfFileWriter(f, strict=False)
            if pdf.prev.encrypted:
                pdf.encrypt(senha or "")
            usados = {n for n, _, _ in fields.enumerate_sig_fields(pdf.prev)}
            i = 1
            while "Assinatura%d" % i in usados:
                i += 1
            campo = "Assinatura%d" % i
            visivel = caixa is not None and carimbo is not None
            estilo = StaticStampStyle.from_pdf_file(
                carimbo, border_width=0, background_layout=SimpleBoxLayoutRule(
                    AxisAlignment.ALIGN_MID, AxisAlignment.ALIGN_MID, Margins(0, 0, 0, 0))) if visivel else None
            assinador = signers.PdfSigner(
                signers.PdfSignatureMetadata(field_name=campo, md_algorithm="sha256", name=certificado.nome,
                                             subfilter=fields.SigSeedSubFilter.PADES),
                token, stamp_style=estilo,
                new_field_spec=fields.SigFieldSpec(campo, on_page=pagina,
                                                   box=tuple(round(v) for v in caixa) if visivel else None))
            d, tmp = tempfile.mkstemp(suffix=".tmp", prefix="justipdf_", dir=pasta)
            with os.fdopen(d, "w+b") as g:
                assinador.sign_pdf(pdf, output=g)
        _conferir(tmp, campo, certificado, senha)
        os.replace(tmp, destino)
        tmp = None
    except ErroAssinatura:
        raise
    except SigningError as e:
        raise ErroAssinatura("Este PDF não aceita mais uma assinatura.\n\n%s" % e) from e
    except PdfError as e:
        raise ErroAssinatura("A estrutura deste PDF não permitiu assinar.\n\n%s" % e) from e
    except OSError as e:
        raise ErroAssinatura("Não consegui gravar o arquivo assinado. Ele está aberto em outro programa?") from e
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


def _conferir(arquivo, campo, certificado, senha):
    """Relê o que foi gravado e confere a assinatura, antes de dizer que deu certo."""
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    with open(arquivo, "rb") as f:
        r = PdfFileReader(f, strict=False)
        if r.encrypted:
            r.decrypt(senha or "")
        s = next(x for x in r.embedded_signatures if x.field_name == campo)
        e = validate_pdf_signature(s, ValidationContext(trust_roots=[certificado.cert], allow_fetching=False))
        if not (e.intact and e.valid) or e.signing_cert.dump() != certificado.cert.dump():
            raise ErroAssinatura("A assinatura gravada não passou na conferência. Nada foi salvo.")
