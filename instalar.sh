#!/bin/sh
# Instala ou atualiza o JustiPDF no Linux e no Mac, sem pedir administrador:
#   curl -fsSL https://rodsoft.com.br/instalar/justipdf | sh
# Descobre o sistema e o processador, baixa o pacote certo do GitHub e confere antes de instalar.
# Para instalar um pacote já baixado:  sh instalar.sh --arquivo JustiPDF-Linux-x86_64.tar.gz
set -eu

principal() {
    base="https://github.com/nihause/justipdf/releases/latest/download"
    parar() { echo "Erro: $*" >&2; exit 1; }

    case "$(uname -m)" in
        x86_64|amd64) maquina=x86_64 ;;
        arm64|aarch64) maquina=arm64 ;;
        *) parar "este processador ($(uname -m)) ainda não tem versão do JustiPDF." ;;
    esac
    case "$(uname -s)" in
        Linux) sistema=Linux; pacote="JustiPDF-Linux-$maquina.tar.gz"
               [ $maquina = x86_64 ] || parar "no Linux só há versão para processadores Intel e AMD de 64 bits." ;;
        Darwin) sistema=Mac
                # Terminal emulado num Mac com chip Apple diz x86_64: vale o chip de verdade
                [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = 1 ] && maquina=arm64
                pacote="JustiPDF-Mac-$maquina.dmg" ;;
        *) parar "no Windows, baixe o instalador em https://rodsoft.com.br/produto/justipdf" ;;
    esac
    echo "Sistema: $sistema $maquina"

    temp="$(mktemp -d)"; trap 'rm -rf "$temp"' EXIT
    if [ "${1:-}" = "--arquivo" ]; then
        cp "$2" "$temp/$pacote"
    else
        command -v curl >/dev/null || parar "falta o curl. No Ubuntu e Debian: sudo apt install curl"
        echo "Baixando $pacote..."
        curl -fL --progress-bar -o "$temp/$pacote" "$base/$pacote" || parar "não consegui baixar. Confira a internet."
        curl -fsSL -o "$temp/somas" "$base/SHA256SUMS.txt" || parar "não consegui baixar a soma de verificação."
        certa="$(awk -v n="$pacote" '$2==n {print $1}' "$temp/somas")"
        if command -v sha256sum >/dev/null; then feita="$(sha256sum "$temp/$pacote" | cut -d' ' -f1)"
        else feita="$(shasum -a 256 "$temp/$pacote" | cut -d' ' -f1)"; fi
        [ -n "$certa" ] && [ "$certa" = "$feita" ] || parar "o arquivo baixado não confere com o publicado. Nada foi instalado."
        echo "Arquivo conferido."
    fi
    if pgrep -x justipdf >/dev/null 2>&1 || pgrep -x JustiPDF >/dev/null 2>&1; then
        parar "o JustiPDF está aberto. Feche e rode de novo."
    fi

    if [ $sistema = Mac ]; then
        lugar=/Applications; [ -w $lugar ] || { lugar="$HOME/Applications"; mkdir -p "$lugar"; }
        mkdir "$temp/disco"
        hdiutil attach -quiet -nobrowse -readonly -mountpoint "$temp/disco" "$temp/$pacote"
        rm -rf "$lugar/JustiPDF.app.novo"
        ditto "$temp/disco/JustiPDF.app" "$lugar/JustiPDF.app.novo" || { hdiutil detach -quiet "$temp/disco"; parar "falha ao copiar."; }
        hdiutil detach -quiet "$temp/disco"
        rm -rf "$lugar/JustiPDF.app"; mv "$lugar/JustiPDF.app.novo" "$lugar/JustiPDF.app"
        "$lugar/JustiPDF.app/Contents/MacOS/JustiPDF" --versao >/dev/null || parar "o programa não abriu neste Mac."
        echo "Pronto. O JustiPDF está em $lugar. Abra pelo Launchpad."
        return
    fi

    lugar="$HOME/.local/share/justipdf"
    mkdir -p "$HOME/.local/share/applications" "$HOME/.local/bin"
    rm -rf "$lugar.novo"; mkdir "$lugar.novo"
    tar -xzf "$temp/$pacote" -C "$lugar.novo" --strip-components=1
    "$lugar.novo/justipdf" --versao >/dev/null 2>"$temp/erro" || {
        # O Qt usa bibliotecas de tela que alguns sistemas enxutos não trazem
        cat "$temp/erro" >&2
        if command -v apt-get >/dev/null; then
            echo "Faltam bibliotecas do sistema. Vou instalar, e ele pode pedir a sua senha."
            sudo apt-get install -y libegl1 libgl1 libopengl0 libfontconfig1 libdbus-1-3 libxkbcommon0 libxkbcommon-x11-0 libxcb-cursor0
        elif command -v dnf >/dev/null; then
            echo "Faltam bibliotecas do sistema. Vou instalar, e ele pode pedir a sua senha."
            sudo dnf install -y mesa-libEGL mesa-libGL libglvnd-opengl fontconfig dbus-libs libxkbcommon libxkbcommon-x11 xcb-util-cursor
        fi
        "$lugar.novo/justipdf" --versao >/dev/null || { rm -rf "$lugar.novo"; parar "o programa não abriu. Precisa de Ubuntu 22.04, Debian 12, Fedora 36 ou mais novo."; }
    }
    rm -rf "$lugar"; mv "$lugar.novo" "$lugar"
    ln -sf "$lugar/justipdf" "$HOME/.local/bin/justipdf"
    cat > "$HOME/.local/share/applications/justipdf.desktop" <<FIM
[Desktop Entry]
Type=Application
Name=JustiPDF
Comment=Leitor de PDF
Exec="$lugar/justipdf" %F
Icon=$lugar/_internal/icones/justipdf.png
Terminal=false
Categories=Office;Viewer;
MimeType=application/pdf;
StartupWMClass=justipdf
FIM
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
    echo "Pronto. Abra o JustiPDF pelo menu de aplicativos ou com: $lugar/justipdf"
}

principal "$@"      # só começa depois de baixado por inteiro
