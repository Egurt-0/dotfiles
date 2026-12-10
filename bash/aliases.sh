# Aliases — carregado pelo bashrc

alias ls='ls --color=auto'
alias grep='grep --color=auto'

# Cores do terminal: verde = letra verde/fundo preto, preto = letra branca/fundo preto
alias verde='printf "\e]10;#00ff00\a\e]11;#000000\a"'
alias preto='printf "\e]10;#ffffff\a\e]11;#000000\a"'

# Dotfiles: atualizar a partir do GitHub
alias dotup='git -C ~/dotfiles pull'
alias pkgpush='git -C ~/dotfiles add packages && git -C ~/dotfiles commit -m "Update package lists" && git -C ~/dotfiles push'

# whois organizado e explicado (bin/whoisx). Saida crua original: \whois alvo
alias whois='whoisx'
