#!/usr/bin/env bash
# Cria os links simbólicos dos dotfiles. Pode rodar quantas vezes quiser.
# Se já existir um arquivo de verdade no lugar, ele é renomeado para *.bak-DATA.
set -euo pipefail

DOTFILES="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"

link() {
    local src="$DOTFILES/$1" dest="$2"

    # Já é o link certo? Nada a fazer.
    if [ "$(readlink "$dest" 2>/dev/null)" = "$src" ]; then
        echo "  ok      $dest"
        return
    fi
    # Existe algo no lugar (arquivo, pasta ou outro link)? Faz backup.
    if [ -e "$dest" ] || [ -L "$dest" ]; then
        mv "$dest" "$dest.bak-$STAMP"
        echo "  backup  $dest -> $dest.bak-$STAMP"
    fi
    mkdir -p "$(dirname "$dest")"
    ln -s "$src" "$dest"
    echo "  link    $dest -> $src"
}

echo "Instalando a partir de $DOTFILES"
link bash/bashrc       ~/.bashrc
link bash/bash_profile ~/.bash_profile
link git/gitconfig     ~/.gitconfig

# Scripts pessoais: cada arquivo em bin/ vira um comando em ~/.local/bin
if [ -d "$DOTFILES/bin" ]; then
    for f in "$DOTFILES"/bin/*; do
        [ -f "$f" ] && link "bin/$(basename "$f")" ~/.local/bin/"$(basename "$f")"
    done
fi

# Serviços de usuário (systemd --user)
if [ -d "$DOTFILES/systemd/user" ]; then
    for f in "$DOTFILES"/systemd/user/*; do
        [ -f "$f" ] && link "systemd/user/$(basename "$f")" \
            ~/.config/systemd/user/"$(basename "$f")"
    done
    systemctl --user daemon-reload 2>/dev/null || true
    systemctl --user enable wifi-vpn-policy.service 2>/dev/null \
        && echo "  serviço wifi-vpn-policy habilitado" || true
fi

# Tabela de redes do wifi-vpn-policy: PRIVADA (tem os SSIDs), fica fora do git.
# Cria um template vazio se ainda não existir nesta máquina.
NETCONF=~/.config/wifi-vpn-policy/networks.conf
if [ ! -f "$NETCONF" ]; then
    mkdir -p "$(dirname "$NETCONF")"
    printf '# Uma regra por linha:  regra | SSID   (regra = ignore | vpn | ask)\n# A linha "default" vale para redes fora da lista.\ndefault = ask\n' > "$NETCONF"
    chmod 600 "$NETCONF"
    echo "  criado  $NETCONF (template vazio)"
fi

# Arquivos de SISTEMA (root). Não rodam por padrão; use: ./install.sh --system
if [ "${1:-}" = "--system" ] && [ -d "$DOTFILES/system" ]; then
    echo "Instalando arquivos de sistema (vai pedir sudo)..."
    while IFS= read -r f; do
        dest="${f#"$DOTFILES/system"}"
        case "$dest" in */bin/*) mode=755 ;; *) mode=644 ;; esac
        sudo install -Dm"$mode" "$f" "$dest" && echo "  system  $dest"
    done < <(find "$DOTFILES/system" -type f)
    echo "  (se mexeu em rede: sudo systemctl restart NetworkManager)"
fi

# Avisos
[ -f ~/.gitconfig.local ] || echo "AVISO: crie ~/.gitconfig.local com seu [user] name/email (veja o README)"
case "$(basename "${SHELL:-}")" in
    bash) ;;
    *) echo "AVISO: seu shell padrão é '$SHELL'. Os aliases são de bash. Rode: chsh -s /bin/bash" ;;
esac
echo "Pronto. Abra um terminal novo (ou rode: exec bash)."
