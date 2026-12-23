# cybernews

Notificador de notícias de segurança para o desktop (KDE Plasma). Roda sozinho de hora em hora,
filtra o que importa e mostra pop-ups por nível (🔴 crítico, 🟠 alto, 🟡 médio), com botões para
abrir a notícia ou perguntar a uma IA. Funciona sem nenhuma IA: elas só entram quando você clica.

## Fluxo

```
feeds RSS ─► fetch.py ─► news.db (SQLite, sem duplicatas)
                              │
              score.py ◄──────┘  KEV (CISA) + EPSS + nº de fontes + rules.toml
                 │
             notify.py ─► 1 pop-up por história, máx. N por dia
                 │
             popup.py  ─► espera o clique: abrir notícia / Claude / ChatGPT (ai.toml)
```

## Comandos

```bash
.venv/bin/python main.py             # varredura manual (coleta + pontua + notifica)
.venv/bin/python main.py --top 20    # ranking com o motivo de cada nota
.venv/bin/python main.py --preview   # pop-ups de exemplo dos 3 níveis
.venv/bin/python main.py --history   # últimas notificações recebidas (com link)
.venv/bin/python main.py --silent    # marca tudo como visto, sem pop-up

systemctl --user list-timers cybernews.timer    # próxima varredura
journalctl --user -u cybernews -n 20            # log das últimas
```

## O que configurar

| Arquivo | Para quê |
|---|---|
| `feeds.toml` | fontes RSS |
| `rules.toml` | palavras-chave, pontos, níveis e limite de pop-ups por dia |
| `ai.toml` | botões de IA, pergunta enviada e seu contexto |
| `assets/` | ícones e faixas coloridas (edite o `.svg`, gere o `.png` com `rsvg-convert`) |

## Instalar em outra máquina

```bash
git clone <este repo> ~/projetos/cybernews && cd ~/projetos/cybernews
python -m venv .venv && .venv/bin/pip install -r requirements.txt
cp systemd/cybernews.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now cybernews.timer
```

A primeira execução só preenche o banco, sem pop-ups.

Notícias com mais de 48h são apagadas sozinhas (`WINDOW_HOURS` em `cybernews/score.py`).
