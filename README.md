# dotfiles

Minhas configurações de Bash e Git para Arch Linux e Kali Linux.

## Instalar numa máquina nova

Com o Arch básico instalado (usuário com sudo, internet e `git`):

```bash
git clone https://github.com/Egurt-0/dotfiles.git ~/dotfiles
~/dotfiles/install.sh        # instala tudo; ./install.sh --help lista as etapas
reboot
modo-mac                     # depois de entrar no Plasma
```

Se uma etapa falhar, as outras continuam e o final mostra o que repetir,
por exemplo `./install.sh flatpak kali`. Pode rodar de novo sem medo: o que já
está pronto é pulado e nenhum arquivo seu é apagado (vira `*.bak-DATA`).

| Etapa | O que faz |
|---|---|
| `links` | bash, git, proxychains, comandos de `bin/`, serviço do wifi-vpn-policy |
| `pacotes` | `pkgs install` (pacman, yay, AUR; apt no Kali) e o hook da lista |
| `flatpak` | apps de `packages/flatpak.txt` |
| `sistema` | arquivos de `system/`, locale, serviços e grupos (usa sudo) |
| `modo-mac` | layouts dos painéis, tema GTK, papel de parede, perfil do Konsole |
| `cybernews` | venv e timer do notificador |
| `kali` | container distrobox `kali` com as ferramentas (2 GB de download, 9 GB em disco) |

Não automático: driver NVIDIA (`sudo pacman -S nvidia-open`), banco do PostgreSQL
(`initdb`), regras do ufw, logins, chaves SSH e a lista de redes do wifi-vpn-policy.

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
| `packages/<distro>.txt`, `arch-aur.txt` | — | programas instalados (gravado pelo `pkgs save`) |
| `packages/*-extra.txt`, `flatpak.txt` | — | dependências mantidas à mão; o `pkgs save` não mexe |
| `kde/` | copiado para `~/.config`, `~/.themes`... | modelos do modo-mac / modo-arch |
| `system/` | `/etc`, `/usr` | arquivos de root |
| `cybernews/` | `~/projetos/cybernews` | cópia do código do notificador |

Para atualizar a cópia do cybernews a partir do projeto original:
`git -C ~/projetos/cybernews archive main | tar x -C ~/dotfiles/cybernews`

O tema em `kde/themes` e `kde/gtk-4.0` é o [WhiteSur](https://github.com/vinceliuice/WhiteSur-gtk-theme), de vinceliuice (licença MIT).

## Fora do repositório (nunca versionar)

- `~/.bashrc.local`: aliases ou variáveis só desta máquina
- `~/.gitconfig.local`: nome, e-mail, credenciais
- `~/.drael_key` e qualquer outra chave
