# dotfiles

Minhas configurações de Bash e Git para Arch Linux e Kali Linux.

## Instalar numa máquina nova

```bash
git clone https://github.com/Egurt-0/dotfiles.git ~/dotfiles
~/dotfiles/install.sh
pkgs install
exec bash
```

No Kali o shell padrão é zsh. Para usar bash: `chsh -s /bin/bash` (vale no próximo login).

Repositório público: clonar e dar `pull` não precisa de login. Não rode `dotup` com o killswitch ligado.

Se for fazer commits nessa máquina, crie `~/.gitconfig.local` (fica fora do repositório):

```ini
[user]
	name = SeuNome
	email = seu-email
```

## Atualizar

```bash
dotup        # = git -C ~/dotfiles pull
exec bash    # recarrega o shell
```

Como tudo é link simbólico, o `pull` já atualiza as configurações.

## Programas (pacotes)

O repositório guarda **configurações**; os **programas** precisam ser instalados em cada sistema.
A lista deles fica em `packages/<distro>.txt`:

```bash
pkgs install   # instala tudo da lista desta distro (pula o que já existe)
pkgs save      # atualiza a lista manualmente
pkgpush        # commit + push só da pasta packages/
```

Automático: rode `pkgs hook` uma vez em cada sistema (pede sudo). Depois disso,
todo `pacman`/`yay`/`apt` que instalar ou remover algo já atualiza a lista sozinho,
e o terminal avisa quando houver mudança para enviar com `pkgpush`.

## Estrutura

| Caminho | Vira | Conteúdo |
|---|---|---|
| `bash/bashrc` | `~/.bashrc` | carrega os módulos abaixo |
| `bash/bash_profile` | `~/.bash_profile` | shells de login carregam o bashrc |
| `bash/aliases.sh` | — | aliases |
| `bash/functions.sh` | — | funções (`velocidade`) |
| `bash/net.sh` | — | `ipv6-*`, `killswitch-*` |
| `bash/distro/<ID>.sh` | — | só carrega se `ID` em `/etc/os-release` bater (arch, kali) |
| `git/gitconfig` | `~/.gitconfig` | config geral; inclui `~/.gitconfig.local` |
| `bin/*` | `~/.local/bin/*` | scripts pessoais (`pkgs`) |
| `packages/*.txt` | — | lista de programas por distro |

## Fora do repositório (nunca versionar)

- `~/.bashrc.local`: aliases ou variáveis só desta máquina
- `~/.gitconfig.local`: nome, e-mail, credenciais
- `~/.drael_key` e qualquer outra chave
