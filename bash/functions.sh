# Funções — carregado pelo bashrc

# velocidade: mede o tempo de resposta da internet (ping), em milissegundos
# Uso: velocidade            (testa com 1.1.1.1)
#      velocidade google.com (testa outro site)
velocidade() {
    local host="${1:-1.1.1.1}" ms nota
    ms=$(LC_ALL=C ping -c 5 -q "$host" 2>/dev/null | awk -F/ '/^rtt/ {printf "%.0f", $5}')
    if [[ -z "$ms" ]]; then echo "Sem resposta de $host (sem internet?)"; return 1; fi
    if   (( ms < 30 ));  then nota="MUITO BOM"
    elif (( ms < 60 ));  then nota="Bom"
    elif (( ms < 100 )); then nota="Médio"
    elif (( ms < 200 )); then nota="Ruim"
    else                      nota="Horrível"
    fi
    echo "$ms ms - $nota"
}
