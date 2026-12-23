"""Notificação: escolhe as histórias importantes e mostra pop-up no desktop.

Regras:
  - 1 notificação por HISTÓRIA (não por notícia): se 3 sites cobrem o mesmo ataque,
    você recebe 1 pop-up, com a notícia de maior score.
  - Uma história notificada nunca é notificada de novo, mesmo que ganhe mais fontes.
  - No máximo `max_per_day` pop-ups por dia e `max_per_run` por varredura (nível crítico
    ignora os dois); o resto fica para depois (se ainda
    estiver na janela de 72h) ou só no banco.
  - Se o pop-up falhar (ex: rodou sem sessão gráfica), a história NÃO é marcada,
    e tenta de novo na próxima execução.
"""

import html
import json
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ai
from .score import WINDOW_HOURS


def pending_stories(conn: sqlite3.Connection, threshold: int) -> list[sqlite3.Row]:
    """Melhor notícia de cada história acima do limite que ainda não foi notificada."""
    since = (datetime.now(timezone.utc) - timedelta(hours=WINDOW_HOURS)).isoformat()
    return conn.execute(
        """
        SELECT i.*,
               (SELECT COUNT(DISTINCT source) FROM items s WHERE s.story_id = i.story_id) AS n_sources
        FROM items i
        WHERE COALESCE(i.published_at, i.fetched_at) >= :since
          AND i.score >= :threshold
          -- nenhuma notícia dessa história foi notificada ainda
          AND NOT EXISTS (SELECT 1 FROM items o
                          WHERE o.story_id = i.story_id AND o.notified_at IS NOT NULL)
          -- e esta é a de maior score da história (desempate: a mais antiga)
          AND i.id = (SELECT b.id FROM items b WHERE b.story_id = i.story_id
                      ORDER BY b.score DESC, b.id ASC LIMIT 1)
        ORDER BY i.score DESC
        """,
        {"since": since, "threshold": threshold},
    ).fetchall()


def sent_today(conn: sqlite3.Connection) -> int:
    """Quantos pop-ups (não silenciosos) já saíram hoje, no horário local."""
    rows = conn.execute("SELECT sent_at FROM notifications WHERE silent = 0").fetchall()
    today = datetime.now().astimezone().date()
    return sum(1 for r in rows if datetime.fromisoformat(r[0]).astimezone().date() == today)


def mark(conn: sqlite3.Connection, item: sqlite3.Row, silent: bool):
    now = datetime.now(timezone.utc).isoformat()
    with conn:
        conn.execute("UPDATE items SET notified_at = ? WHERE story_id = ?", (now, item["story_id"]))
        conn.execute(
            "INSERT INTO notifications (story_id, item_id, sent_at, silent) VALUES (?, ?, ?, ?)",
            (item["story_id"], item["id"], now, int(silent)),
        )


ASSETS = Path(__file__).resolve().parent.parent / "assets"
POPUP_SCRIPT = Path(__file__).resolve().parent / "popup.py"

# Design de cada nível. Três sinais redundantes (cor, forma do ícone, texto), para
# o nível ser reconhecível mesmo de relance ou para quem não distingue bem cores.
#   urgency: "critical" no Plasma = fica na tela até você fechar
#   sound:   nome do som do tema (ocean); None = silencioso
LEVELS = {
    "critico": {"label": "CRÍTICO", "emoji": "🔴", "urgency": "critical", "sound": "dialog-error-critical"},
    "alto":    {"label": "ALTO",    "emoji": "🟠", "urgency": "normal",   "sound": "message-attention"},
    "medio":   {"label": "MÉDIO",   "emoji": "🟡", "urgency": "normal",   "sound": None},
}


def level_for(score: int, levels: dict) -> str:
    if score >= levels["critico"]:
        return "critico"
    if score >= levels["alto"]:
        return "alto"
    return "medio"


def show_popup(item, level: str) -> bool:
    """Mostra o pop-up no estilo do nível. Devolve False se não conseguiu."""
    if not shutil.which("notify-send"):
        return False
    style = LEVELS[level]
    title = f"{style['emoji']} {style['label']} · {html.escape(item['title'])}"

    extra = f" · {item['n_sources']} fontes" if item["n_sources"] > 1 else ""
    banner = ASSETS / f"faixa-{level}.png"
    body = (
        # O Plasma ignora cor em texto, mas mostra imagens locais: a faixa colorida é uma imagem.
        (f'<img src="file://{banner}"/>\n' if banner.exists() else "")
        + f"<b>{html.escape(item['source'])}</b>{extra} · score {item['score']}\n"
        + f"<i>{html.escape(item['score_reasons'] or '')}</i>"
    )
    # o link no texto continua útil depois que o pop-up vai pro histórico (lá os botões não funcionam)
    if ai._safe_url(item["url"]):
        body += f'\n<a href="{html.escape(item["url"], quote=True)}">Abrir notícia →</a>'

    cmd = ["notify-send", "--app-name=cybernews", f"--urgency={style['urgency']}",
           f"--icon={ASSETS / (level + '.svg')}"]
    if style["sound"]:
        cmd.append(f"--hint=string:sound-name:{style['sound']}")
    else:
        cmd.append("--hint=boolean:suppress-sound:true")
    if style["urgency"] != "critical":
        # alto/médio ficam 20s na tela (o padrão é ~5s): dá tempo de clicar num botão.
        # Depois vão pro histórico, onde os botões não funcionam mais, só o link do texto.
        cmd.append("--expire-time=20000")

    # O pop-up com botões precisa de um processo esperando o clique; o main.py não pode
    # ficar parado. Então: confirmamos que o servidor de notificações responde (para
    # continuar sabendo se falhou) e lançamos o pop-up como processo independente.
    if not _notification_server_up():
        return False
    payload = json.dumps({"notify_cmd": cmd, "title": title, "body": body,
                          "actions": ai.build_actions(item)})
    popup = [sys.executable, str(POPUP_SCRIPT), payload]
    try:
        if shutil.which("systemd-run"):
            # unidade própria: o systemd não mata o pop-up quando o cybernews.service termina
            subprocess.run(["systemd-run", "--user", "--collect", "--quiet",
                            "--description=cybernews pop-up", *popup],
                           check=True, timeout=10, capture_output=True)
        else:
            subprocess.Popen(popup, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except (subprocess.SubprocessError, OSError):
        return False


def _notification_server_up() -> bool:
    """Pergunta ao Plasma (via D-Bus) se ele está aceitando notificações."""
    try:
        subprocess.run(
            ["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
             "--object-path", "/org/freedesktop/Notifications",
             "--method", "org.freedesktop.Notifications.GetServerInformation"],
            check=True, timeout=5, capture_output=True,
        )
        return True
    except (subprocess.SubprocessError, OSError):
        return False


def preview(levels: dict):
    """Mostra um pop-up de exemplo de cada nível, sem tocar no banco."""
    examples = [
        ("critico", 95, "Hackers breach NSA and U.S. Air Force networks in coordinated attack",
         "5 fontes +45, alvo de alto perfil +30, incidente grande +20"),
        ("alto", 75, "Critical wormable Windows 11 SMB flaw gets public exploit",
         "exploração ativa +25, crítico/RCE +15, superfície massiva +20, software relevante +10"),
        ("medio", 50, "DDoS attack in Ireland causes $10 million in losses for Uber",
         "3 fontes +30, incidente grande +20"),
    ]
    for level, score, title, reasons in examples:
        fake = {"title": f"[EXEMPLO] {title}", "source": "preview", "n_sources": 1,
                "score": score, "score_reasons": reasons, "url": "https://example.com"}
        show_popup(fake, level)


def run(conn: sqlite3.Connection, levels: dict, max_per_day: int, max_per_run: int,
        silent: bool) -> list[str]:
    """Notifica o que estiver pendente. Devolve linhas de log para o terminal."""
    log = []
    stories = pending_stories(conn, levels["medio"])
    if silent:
        for it in stories:
            mark(conn, it, silent=True)
        if stories:
            log.append(f"modo silencioso: {len(stories)} histórias marcadas como vistas sem pop-up")
        return log

    budget = min(max_per_day - sent_today(conn), max_per_run)
    waiting = 0
    for it in stories:
        level = level_for(it["score"], levels)
        if budget <= 0 and level != "critico":
            waiting += 1
            continue
        if show_popup(it, level):
            mark(conn, it, silent=False)
            budget -= 1
            log.append(f"{LEVELS[level]['emoji']} notificado ({LEVELS[level]['label']}): {it['title']}")
        else:
            log.append(f"! pop-up falhou (sem sessão gráfica?), tento de novo depois: {it['title']}")
    if waiting:
        log.append(f"limite atingido, {waiting} histórias na fila")
    return log
