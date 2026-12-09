# Liga/desliga IPv6 no sistema todo (temporario: volta ao normal no reboot).
# Carregado pelo ~/.bashrc. Comandos: ipv6-off, ipv6-on, ipv6-status

ipv6-status() {
    local all
    all=$(sysctl -n net.ipv6.conf.all.disable_ipv6)
    if [ "$all" = "1" ]; then
        printf '\e[32mIPv6 DESLIGADO\e[0m (modo anonimo)\n'
    else
        printf '\e[33mIPv6 LIGADO\e[0m\n'
    fi
    ip -6 -br addr show scope global 2>/dev/null | grep . || echo "  (nenhum endereco IPv6 global)"
}

ipv6-off() {
    # desliga em todas as interfaces, mas mantem ::1 no loopback (evita quebrar servicos locais)
    sudo sysctl -q -w net.ipv6.conf.all.disable_ipv6=1 \
                      net.ipv6.conf.default.disable_ipv6=1 \
                      net.ipv6.conf.lo.disable_ipv6=0 || return 1
    ipv6-status
}

ipv6-on() {
    sudo sysctl -q -w net.ipv6.conf.all.disable_ipv6=0 \
                      net.ipv6.conf.default.disable_ipv6=0 || return 1
    # faz o NetworkManager pegar o endereco IPv6 de novo sem derrubar a conexao
    local dev
    for dev in $(nmcli -t -f DEVICE,TYPE device status | awk -F: '$2=="wifi"||$2=="ethernet"{print $1}'); do
        sudo nmcli device reapply "$dev" >/dev/null 2>&1
    done
    echo "aguardando endereco IPv6..."
    sleep 3
    ipv6-status
}

# Kill switch: com ele ligado, so o Tor fala com a internet.
# Tudo que tentar sair direto (nmap -sS, ferramentas em Go sem -proxy, DNS, UDP...) e bloqueado.
# Rede local continua liberada (exceto DNS). Temporario: some no reboot.
# Carregado pelo ~/.bashrc. Comandos: killswitch-on, killswitch-off, killswitch-status

killswitch-on() {
    # Usuário do Tor muda por distro (arch: tor, kali: debian-tor) — definido em distro/*.sh
    sudo nft -f - <<EOF || return 1
table inet killswitch
delete table inet killswitch
table inet killswitch {
    chain output {
        type filter hook output priority 0; policy accept;

        oifname "lo" accept                      # localhost (proxychains -> Tor 127.0.0.1:9050)
        meta skuid "${TOR_USER:-tor}" accept                  # so o processo do Tor sai pra internet

        # DNS fora do Tor vazaria o nome do alvo pro roteador/provedor
        meta l4proto { tcp, udp } th dport 53 log prefix "KILLSWITCH-DNS: " flags skuid drop

        # rede local liberada (P2P, LAN, mitm6, DHCP)
        ip  daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16, 224.0.0.0/4, 255.255.255.255 } accept
        ip6 daddr { fe80::/10, fc00::/7, ff00::/8 } accept

        # todo o resto: bloqueia e registra no log do kernel
        limit rate 10/second log prefix "KILLSWITCH: " flags skuid
        # TCP recusado na hora ("No route to host") em vez de travar ate o timeout
        meta l4proto tcp reject with icmpx admin-prohibited
        drop
    }
}
EOF
    sudo touch /run/killswitch.on   # marcador pro prompt (/run e apagado no reboot, igual as regras)
    killswitch-status
}

killswitch-off() {
    sudo nft delete table inet killswitch 2>/dev/null
    sudo rm -f /run/killswitch.on
    killswitch-status
}

# ---- avisos no terminal ----
# 1) prompt mostra [KILLSWITCH] em vermelho enquanto estiver ligado
# 2) depois de rodar uma ferramenta de rede com ele ligado, explica o possivel bloqueio
__KS_NET_TOOLS='nmap|masscan|curl|wget|ping6?|traceroute|nuclei|httpx|ffuf|gobuster|feroxbuster|subfinder|amass|dig|nslookup|host|whois|ssh|scp|nc|ncat|git|pip|pacman|yay|sqlmap|hydra|nikto|whatweb|wpscan|dirb|wfuzz|enum4linux|smbclient|crackmapexec|nxc|netexec'
__KS_BASE_PS1=${__KS_BASE_PS1:-$PS1}
__ks_last_hist=

__ks_prompt() {
    local rc=$? hist cmd
    # /run/host/run = o /run do Arch visto de dentro de um container distrobox
    if [ -e /run/killswitch.on ] || [ -e /run/host/run/killswitch.on ]; then
        PS1='\[\e[1;31m\][KILLSWITCH]\[\e[0m\] '"$__KS_BASE_PS1"
        hist=$(history 1)
        cmd=${hist#*[0-9]  }
        if [ "$hist" != "$__ks_last_hist" ] && [ -n "$__ks_last_hist" ] \
           && printf '%s' "$cmd" | grep -qE "(^|[ ;|&/])($__KS_NET_TOOLS)( |$)"; then
            if ! printf '%s' "$cmd" | grep -qE 'proxychains|-proxy|--proxy'; then
                printf '\e[1;31m[kill switch]\e[0m voce rodou SEM proxychains: trafego direto pra internet foi BLOQUEADO.\n'
                printf '              Use: proxychains4 %s   |   ou desligue: killswitch-off\n' "$cmd"
            elif printf '%s' "$cmd" | grep -qE 'nmap' && ! printf '%s' "$cmd" | grep -qE -- '-sT' \
                 && printf '%s' "$cmd" | grep -qE -- '(^|[ ;|&])sudo |-s[SUANFXWMYZO]|-O( |$)|-sn'; then
                printf '\e[1;31m[kill switch]\e[0m nmap sem -sT usa pacotes raw que o proxychains nao redireciona: foram BLOQUEADOS.\n'
                printf '              Use: proxychains4 nmap -sT -Pn -n ...\n'
            elif [ "$rc" -ne 0 ]; then
                printf '\e[1;33m[kill switch]\e[0m comando falhou com o kill switch ligado. Pode ter sido bloqueio: killswitch-status\n'
            fi
        fi
        __ks_last_hist=$hist
    else
        PS1=$__KS_BASE_PS1
        __ks_last_hist=$(history 1)
    fi
    return $rc
}

case ";$PROMPT_COMMAND;" in
    *";__ks_prompt;"*) ;;
    *) PROMPT_COMMAND="__ks_prompt${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;;
esac

killswitch-status() {
    if sudo nft list table inet killswitch >/dev/null 2>&1; then
        printf '\e[32mKILL SWITCH LIGADO\e[0m - so o Tor sai pra internet\n'
        local logs
        logs=$(sudo journalctl -k -b --since "-10min" --no-pager -o short-iso 2>/dev/null | grep KILLSWITCH | tail -5)
        if [ -n "$logs" ]; then
            echo "Ultimos bloqueios (10 min):"
            echo "$logs" | sed -E 's/.*(KILLSWITCH[^:]*:).*(DST=[^ ]+).*(PROTO=[^ ]+).*/  \1 \2 \3/'
        fi
    else
        printf '\e[33mKILL SWITCH DESLIGADO\e[0m - trafego normal\n'
    fi
}
