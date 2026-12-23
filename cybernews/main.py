"""Ponto de entrada: busca as notícias, salva as novas, pontua e notifica.

Uso:
  python main.py            # coleta + pontua + notifica
  python main.py --silent   # coleta + pontua, marca tudo como visto sem pop-up
  python main.py --top 15   # mostra as 15 notícias com maior score (sem coletar)
  python main.py --preview  # mostra um pop-up de exemplo de cada nível
  python main.py --history  # as últimas notificações que você recebeu (com link)
"""

import argparse
from pathlib import Path

from cybernews import db, fetch, notify, score

BASE = Path(__file__).resolve().parent
FEEDS_FILE = BASE / "feeds.toml"
RULES_FILE = BASE / "rules.toml"
DB_FILE = BASE / "news.db"
KEV_CACHE = BASE / "kev_cache.json"


def show_history(conn, n: int, levels: dict):
    """Últimas notificações enviadas, para rever uma que sumiu da tela."""
    from datetime import datetime
    rows = conn.execute(
        "SELECT n.sent_at, i.score, i.source, i.title, i.url, i.score_reasons "
        "FROM notifications n JOIN items i ON i.id = n.item_id "
        "WHERE n.silent = 0 ORDER BY n.sent_at DESC LIMIT ?", (n,)
    ).fetchall()
    if not rows:
        print("nenhuma notificação enviada ainda.")
    for r in rows:
        when = datetime.fromisoformat(r["sent_at"]).astimezone().strftime("%d/%m %H:%M")
        emoji = notify.LEVELS[notify.level_for(r["score"], levels)]["emoji"]
        print(f"{emoji} {when}  score {r['score']}  ({r['source']})")
        print(f"   {r['title']}")
        print(f"   {r['url']}")
        print(f"   └ {r['score_reasons']}\n")


def show_top(conn, n: int, levels: dict):
    rows = conn.execute(
        "SELECT score, source, title, score_reasons, notified_at FROM items "
        "WHERE score IS NOT NULL ORDER BY score DESC LIMIT ?", (n,)
    ).fetchall()
    for r in rows:
        if r["notified_at"]:
            mark = "✓ "
        elif r["score"] >= levels["medio"]:
            mark = notify.LEVELS[notify.level_for(r["score"], levels)]["emoji"]
        else:
            mark = "  "
        print(f"{mark} {r['score']:>4}  ({r['source']}) {r['title']}")
        print(f"         └ {r['score_reasons'] or 'sem sinais'}")
    print("\n🔴 crítico  🟠 alto  🟡 médio (vão notificar)   ✓ = já notificado/visto")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--top", type=int, metavar="N", help="mostra o ranking e sai")
    parser.add_argument("--silent", action="store_true", help="marca como visto sem pop-up")
    parser.add_argument("--preview", action="store_true", help="pop-ups de exemplo dos 3 níveis")
    parser.add_argument("--history", type=int, nargs="?", const=10, metavar="N",
                        help="últimas N notificações recebidas (padrão 10)")
    args = parser.parse_args()

    conn = db.connect(DB_FILE)
    settings, rules = score.load_rules(RULES_FILE)

    if args.history:
        show_history(conn, args.history, settings["levels"])
        return
    if args.top:
        show_top(conn, args.top, settings["levels"])
        return
    if args.preview:
        notify.preview(settings["levels"])
        return

    # Na primeira execução tudo pareceria "novo" e viriam dezenas de pop-ups.
    first_run = db.is_first_run(conn)

    feeds = fetch.load_feeds(FEEDS_FILE)
    items, errors = fetch.fetch_all(feeds)
    new = db.save_items(conn, items, score.WINDOW_HOURS)
    db.mark_used(conn)
    errors += score.score_recent(conn, rules, KEV_CACHE)
    log = notify.run(conn, settings["levels"], settings["max_per_day"],
                     settings["max_per_run"], silent=args.silent or first_run)
    purged = db.purge(conn, score.WINDOW_HOURS)

    print(f"{len(items)} notícias baixadas de {len(feeds)} fontes, {len(new)} novas.")
    if first_run:
        print("  primeira execução: nada foi notificado, só preenchi o banco.")
    if purged:
        print(f"  limpeza: {purged} notícias com mais de {score.WINDOW_HOURS}h apagadas.")
    for line in log:
        print(f"  {line}")
    for err in errors:
        print(f"  ! {err}")


if __name__ == "__main__":
    main()
