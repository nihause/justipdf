#!/bin/sh
# Na primeira vez cria um ambiente próprio e instala o que falta.
aqui="$(cd "$(dirname "$0")" && pwd)"
amb="$HOME/.justipdf/venv"
avisar() {
    echo "$1"
    command -v notify-send >/dev/null && notify-send JustiPDF "$1"
}
tem='import importlib.util as u, sys; sys.exit(not all(map(u.find_spec, ("PySide6", "pypdfium2", "pyhanko", "pkcs11"))))'
if ! "$amb/bin/python" -c "$tem" 2>/dev/null; then
    python3 -m venv "$amb" && "$amb/bin/pip" install -r "$aqui/requirements.txt" || {
        avisar "Faltou algo. No Ubuntu/Debian: sudo apt install python3-venv"; exit 1; }
fi
if [ "$(uname)" = Linux ]; then
    # Põe o JustiPDF, com ícone, no menu de aplicativos.
    menu="$HOME/.local/share/applications"
    if [ ! -f "$menu/justipdf.desktop" ]; then
        mkdir -p "$menu" && printf '[Desktop Entry]\nType=Application\nName=JustiPDF\nComment=Leitor de PDF\nExec=sh "%s/justipdf.sh" %%F\nIcon=%s/icones/justipdf.png\nCategories=Office;\nMimeType=application/pdf;\n' "$aqui" "$aqui" > "$menu/justipdf.desktop"
    fi
    # Sem Wayland, o Qt usa bibliotecas do sistema que nem todo Linux traz.
    qt='import ctypes, importlib.util as u; ctypes.CDLL(u.find_spec("PySide6").submodule_search_locations[0] + "/Qt/plugins/platforms/libqxcb.so")'
    if [ -z "$WAYLAND_DISPLAY$QT_QPA_PLATFORM" ] && ! "$amb/bin/python" -c "$qt" 2>/dev/null; then
        avisar "Faltam bibliotecas de tela. No Ubuntu/Debian: sudo apt install libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 libxcb-shape0 libxcb-xkb1 libxkbcommon-x11-0"
        exit 1
    fi
fi
exec "$amb/bin/python" "$aqui/justipdf.py" "$@"
