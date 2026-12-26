# -*- coding: utf-8 -*-
"""Apresenta o JustiPDF ao sistema como programa que abre .pdf.

No Windows grava só no perfil do usuário (HKEY_CURRENT_USER), sem precisar de administrador.
A escolha final do programa padrão é sempre da pessoa: o Windows não deixa um programa se impor.

Rodar direto:  python registro.py            registra
               python registro.py remover    desfaz
"""
import os
import subprocess
import sys
from pathlib import Path

PASTA = Path(__file__).resolve().parent
PROG = "JustiPDF.Documento"


def _windows(remover=False):
    import ctypes
    import winreg as w
    icone = str(PASTA / "icones" / "justipdf.ico")
    if getattr(sys, "frozen", False):
        comando = '"%s" "%%1"' % sys.executable
    else:
        exe = Path(sys.executable).with_name("pythonw.exe")
        comando = '"%s" "%s" "%%1"' % (exe if exe.exists() else sys.executable, PASTA / "justipdf.py")
    classe, cap = r"Software\Classes\%s" % PROG, r"Software\JustiPDF\Capabilities"

    def por(chave, nome, valor):
        with w.CreateKey(w.HKEY_CURRENT_USER, chave) as k:
            w.SetValueEx(k, nome, 0, w.REG_SZ, valor)

    def tirar(chave, nome=None):
        try:
            if nome is None:
                w.DeleteKey(w.HKEY_CURRENT_USER, chave)
            else:
                with w.OpenKey(w.HKEY_CURRENT_USER, chave, 0, w.KEY_SET_VALUE) as k:
                    w.DeleteValue(k, nome)
        except OSError:
            pass
    if remover:
        tirar(r"Software\Classes\.pdf\OpenWithProgids", PROG)
        tirar(r"Software\RegisteredApplications", "JustiPDF")
        for k in (r"\shell\open\command", r"\shell\open", r"\shell", r"\DefaultIcon", r"\Application", ""):
            tirar(classe + k)
        for k in (cap + r"\FileAssociations", cap, r"Software\JustiPDF"):
            tirar(k)
    else:
        por(classe, "", "Documento PDF")
        por(classe + r"\DefaultIcon", "", icone)
        por(classe + r"\Application", "ApplicationName", "JustiPDF")
        por(classe + r"\Application", "ApplicationIcon", icone)
        por(classe + r"\Application", "AppUserModelID", "Niehues.JustiPDF")
        por(classe + r"\shell\open", "FriendlyAppName", "JustiPDF")
        por(classe + r"\shell\open\command", "", comando)
        por(r"Software\Classes\.pdf\OpenWithProgids", PROG, "")
        por(cap, "ApplicationName", "JustiPDF")
        por(cap, "ApplicationDescription", "Leitor de PDF")
        por(cap, "ApplicationIcon", icone)
        por(cap + r"\FileAssociations", ".pdf", PROG)
        por(r"Software\RegisteredApplications", "JustiPDF", cap)
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)     # atualiza ícones e menus


def registrar():
    """Devolve o texto que explica o que falta a pessoa fazer."""
    if os.name == "nt":
        _windows()
        return ("O JustiPDF já aparece no Windows. Falta escolher, e isso só você pode fazer:\n\n"
                "1. Clique com o botão direito em qualquer arquivo .pdf\n"
                "2. Abrir com > Escolher outro aplicativo\n"
                "3. Selecione JustiPDF (pode estar em \"Mais aplicativos\")\n"
                "4. Marque \"Sempre usar este aplicativo\" e confirme")
    if sys.platform == "darwin":
        return ("No Mac quem escolhe é você, pelo Finder:\n\n"
                "1. Clique num arquivo .pdf com o botão direito e escolha Obter Informações\n"
                "2. Em Abrir com, selecione JustiPDF\n"
                "3. Clique em Alterar Tudo")
    subprocess.run(["xdg-mime", "default", "justipdf.desktop",
                    "application/pdf"], check=True)
    return "Pronto. Os arquivos .pdf passam a abrir no JustiPDF."


if __name__ == "__main__":
    if sys.argv[1:] == ["remover"] and os.name == "nt":
        _windows(remover=True)
        print("Registro removido.")
    else:
        print(registrar())
