# Só carregado dentro de container distrobox (ex: o Kali dentro do Arch).
#
# O container usa a rede e o firewall do Arch, mas não tem permissão para
# mexer neles. Então estes comandos são repassados para o Arch rodar,
# via distrobox-host-exec (o sudo pede a senha do Arch).
for __f in ipv6-on ipv6-off ipv6-status killswitch-on killswitch-off killswitch-status; do
    eval "$__f() { distrobox-host-exec bash -ic $__f; }"
done
unset __f
