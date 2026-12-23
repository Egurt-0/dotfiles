#!/usr/bin/env bash
# Deixa uma máquina nova igual à minha. Pode rodar quantas vezes quiser:
# o que já está pronto é pulado, e o que já existia vira *.bak-DATA.
#
#   ./install.sh              tudo, na ordem abaixo
#   ./install.sh ETAPA...     só essas etapas (ex: ./install.sh links kali)
#
# Etapas:
#   links      bash, git, proxychains, bin/ e serviços do usuário
#   pacotes    programas (pacman + AUR no Arch, apt no Kali) e o hook da lista
#   flatpak    apps do Flathub
#   sistema    arquivos do /etc e /usr, serviços e grupos (sudo)
#   modo-mac   layouts, tema GTK e papel de parede do modo-mac / modo-arch
#   cybernews  notificador de notícias (venv + timer)
#   kali       container distrobox "kali" com as ferramentas
#
# No Kali só existem "links" e "pacotes". Rode como usuário normal, não como root.
set -euo pipefail

DOTFILES="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
DISTRO="$(. /etc/os-release && echo "$ID")"

[ "$(id -u)" -ne 0 ] || { echo "Rode como seu usuário, sem sudo (ele pede a senha quando precisar)."; exit 1; }

# ---------- ajudantes ----------

link() {   # link <arquivo no repo> <destino>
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

# Copia só se ainda não existir: são arquivos que os programas alteram,
# então link sujaria o repo e sobrescrever apagaria o que você ajustou.
semear() {   # semear <arquivo ou pasta no repo> <destino>
    if [ -e "$2" ]; then echo "  ok      $2"; return; fi
    mkdir -p "$(dirname "$2")"
    cp -r "$DOTFILES/$1" "$2"
    echo "  criado  $2"
}

# ---------- etapas ----------

etapa_links() {
    local f
    link bash/bashrc       ~/.bashrc
    link bash/bash_profile ~/.bash_profile
    link git/gitconfig     ~/.gitconfig
    link proxychains/proxychains.conf ~/.proxychains/proxychains.conf

    # Cada arquivo em bin/ vira um comando em ~/.local/bin
    for f in "$DOTFILES"/bin/*; do
        [ ! -f "$f" ] || link "bin/$(basename "$f")" ~/.local/bin/"$(basename "$f")"
    done
    # O modo-visual descobre o modo pelo nome com que foi chamado
    ln -sfn modo-visual ~/.local/bin/modo-mac
    ln -sfn modo-visual ~/.local/bin/modo-arch

    [ "$DISTRO" = arch ] || return 0

    # Serviços de usuário (systemd --user)
    for f in "$DOTFILES"/systemd/user/*; do
        [ ! -f "$f" ] || link "systemd/user/$(basename "$f")" ~/.config/systemd/user/"$(basename "$f")"
    done
    systemctl --user daemon-reload
    systemctl --user enable wifi-vpn-policy.service

    # Tabela de redes: PRIVADA (tem os SSIDs), fica fora do git.
    local netconf=~/.config/wifi-vpn-policy/networks.conf
    if [ ! -f "$netconf" ]; then
        mkdir -p "$(dirname "$netconf")"
        printf '# Uma regra por linha:  regra | SSID   (regra = ignore | vpn | ask)\n# A linha "default" vale para redes fora da lista.\ndefault = ask\n' > "$netconf"
        chmod 600 "$netconf"
        echo "  criado  $netconf (template vazio)"
    fi
}

etapa_pacotes() {
    "$DOTFILES/bin/pkgs" install
    # Só depois de instalar tudo: o hook regrava a lista a cada instalação,
    # e no meio do caminho ela ficaria pela metade.
    local hook=/etc/pacman.d/hooks/dotfiles-pkgs.hook
    [ "$DISTRO" = kali ] && hook=/etc/apt/apt.conf.d/99dotfiles-pkgs
    [ -f "$hook" ] || "$DOTFILES/bin/pkgs" hook
}

etapa_flatpak() {
    local apps
    mapfile -t apps < <(grep . "$DOTFILES/packages/flatpak.txt")
    sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    sudo flatpak install -y --noninteractive --or-update flathub "${apps[@]}"
}

etapa_sistema() {
    local f dest mode u g
    while IFS= read -r f; do
        dest="${f#"$DOTFILES/system"}"
        case "$dest" in */bin/*) mode=755 ;; *) mode=644 ;; esac
        sudo install -Dm"$mode" "$f" "$dest"
        echo "  system  $dest"
    done < <(find "$DOTFILES/system" -type f)

    # O bashrc usa en_US.UTF-8; o sistema, normalmente, pt_BR
    if ! locale -a | grep -qi '^en_US\.utf-\?8$'; then
        sudo sed -i 's/^#\(en_US\.UTF-8 UTF-8\)/\1/; s/^#\(pt_BR\.UTF-8 UTF-8\)/\1/' /etc/locale.gen
        sudo locale-gen
    fi

    # Só habilita (vale a partir do próximo boot): ligar agora derrubaria a rede
    # ou abriria a tela de login no meio da instalação.
    for u in NetworkManager bluetooth cronie docker libvirtd plasmalogin power-profiles-daemon \
             proton.VPN systemd-timesyncd tailscaled thermald tor ufw; do
        if systemctl cat "$u.service" >/dev/null 2>&1; then
            sudo systemctl enable "$u.service" || echo "  AVISO: não consegui habilitar $u"
        else
            echo "  AVISO: serviço $u não existe aqui (pacote não instalado?)"
        fi
    done
    sudo systemctl enable fstrim.timer

    for g in docker wireshark; do
        getent group "$g" >/dev/null && sudo usermod -aG "$g" "$(id -un)"
    done
    return 0
}

etapa_modo_mac() {
    local d=~/.config/modo-visual m f wall
    for m in mac arch; do
        for f in plasma-org.kde.plasma.desktop-appletsrc plasmashellrc; do
            semear "kde/modo-visual/$m/$f" "$d/$m/$f"
        done
    done
    semear kde/modo-visual/flatpak-global "$d/flatpak-global"

    for f in gtk-Dark.css assets windows-assets; do
        semear "kde/gtk-4.0/$f" ~/.config/gtk-4.0/"$f"
    done
    for f in Hacker.profile Hacker.colorscheme; do
        semear "kde/konsole/$f" ~/.local/share/konsole/"$f"
    done
    if [ ! -f ~/.config/Kvantum/kvantum.kvconfig ]; then
        mkdir -p ~/.config/Kvantum
        printf '[General]\ntheme=WhiteSurDark\n' > ~/.config/Kvantum/kvantum.kvconfig
    fi

    if [ ! -f "$d/wallpaper" ]; then
        # Antes do primeiro login gráfico o xdg-user-dir ainda não sabe a pasta e devolve a home
        wall="$(xdg-user-dir PICTURES 2>/dev/null || true)"
        if [ -z "$wall" ] || [ "${wall%/}" = "$HOME" ]; then wall=~/Imagens; fi
        wall="$wall/Wallpapers/arch-alchemy-4k.png"
        semear kde/wallpapers/arch-alchemy-4k.png "$wall"
        echo "$wall" > "$d/wallpaper"
        # os layouts apontam para ~/Imagens; ajusta se a pasta tiver outro nome
        sed -i "s#@HOME@/Imagens/Wallpapers/arch-alchemy-4k.png#$wall#" "$d"/{mac,arch}/*appletsrc
    fi

    # Tema GTK em ~/.themes (e não em /usr/share) porque é o que os Flatpaks enxergam
    semear kde/themes/WhiteSur-Dark ~/.themes/WhiteSur-Dark
}

etapa_cybernews() {
    local p=~/projetos/cybernews f
    # Se o projeto já existe nesta máquina, usa o que está lá.
    [ -e "$p" ] || link cybernews "$p"
    [ -x "$p/.venv/bin/python" ] || python3 -m venv "$p/.venv"
    "$p/.venv/bin/pip" install -q --disable-pip-version-check -r "$p/requirements.txt"
    for f in cybernews.service cybernews.timer; do
        semear "cybernews/systemd/$f" ~/.config/systemd/user/"$f"
    done
    systemctl --user daemon-reload
    systemctl --user enable --now cybernews.timer
}

etapa_kali() {
    # podman = container sem root, como na máquina original
    export DBX_CONTAINER_MANAGER=podman
    if podman container exists kali; then
        echo "  ok      container kali já existe"
    else
        distrobox create --yes --name kali --image docker.io/kalilinux/kali-rolling:latest
    fi
    # A home é compartilhada: dentro do Kali os mesmos links já valem.
    echo "  instalando as ferramentas do Kali (demora, são alguns GB)..."
    distrobox enter kali -- "$DOTFILES/install.sh" pacotes
}

# ---------- execução ----------

case "$DISTRO" in
    arch) TODAS=(links pacotes flatpak sistema modo-mac cybernews kali) ;;
    kali) TODAS=(links pacotes) ;;
    *)    TODAS=(links) ;;
esac

case "${1:-}" in
    -h|--help) sed -n '2,/^set -/{/^#/s/^# \{0,1\}//p}' "$0"; exit 0 ;;
    --system)  set -- sistema ;;   # nome antigo
esac
[ $# -gt 0 ] || set -- "${TODAS[@]}"

for e in "$@"; do
    case " ${TODAS[*]} " in
        *" $e "*) ;;
        *) echo "Etapa '$e' não existe no $DISTRO. Disponíveis: ${TODAS[*]}"; exit 1 ;;
    esac
done

# Uma etapa que falha não impede as outras; o resumo no fim mostra quais foram.
falhou=()
for e in "$@"; do
    printf '\n\e[1m== %s\e[0m\n' "$e"
    # O subshell com "set -e" próprio para a etapa no primeiro erro
    # (dentro de um "if" o bash ignoraria o set -e).
    set +e
    ( set -e; "etapa_${e//-/_}" )
    rc=$?
    set -e
    [ $rc -eq 0 ] || falhou+=("$e")
done

echo
[ -f ~/.gitconfig.local ] || echo "AVISO: crie ~/.gitconfig.local com seu [user] name/email (veja o README)"
case "$(basename "${SHELL:-}")" in
    bash) ;;
    *) echo "AVISO: seu shell padrão é '${SHELL:-?}'. Os aliases são de bash. Rode: chsh -s /bin/bash" ;;
esac

if [ ${#falhou[@]} -gt 0 ]; then
    printf '\e[31mFALHARAM: %s\e[0m\nVeja o erro acima e repita só elas: ./install.sh %s\n' "${falhou[*]}" "${falhou[*]}"
    exit 1
fi
printf '\e[32mPronto.\e[0m Abra um terminal novo (ou rode: exec bash).\n'
[ "$DISTRO" != arch ] || echo "Máquina nova? Reinicie, entre no Plasma e rode: modo-mac"
