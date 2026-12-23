"""Banco SQLite: guarda as notícias e impede duplicatas."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id            INTEGER PRIMARY KEY,
    url           TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL,
    source        TEXT NOT NULL,
    published_at  TEXT,
    fetched_at    TEXT NOT NULL,
    summary_raw   TEXT,
    summary_ai    TEXT,
    cve_ids       TEXT,
    score         INTEGER,
    score_reasons TEXT,
    notified_at   TEXT,
    read_at       TEXT,
    story_id      INTEGER
);
CREATE INDEX IF NOT EXISTS idx_items_fetched ON items(fetched_at);

-- Histórico do que já virou notificação (1 linha por história).
-- silent = 1: marcada como vista sem mostrar pop-up (primeira execução, --silent).
CREATE TABLE IF NOT EXISTS notifications (
    id       INTEGER PRIMARY KEY,
    story_id INTEGER NOT NULL,
    item_id  INTEGER NOT NULL,
    sent_at  TEXT NOT NULL,
    silent   INTEGER NOT NULL DEFAULT 0
);
"""


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row  # permite acessar colunas por nome: row["title"]
    _migrate(conn)
    conn.executescript(SCHEMA)
    return conn


def _migrate(conn: sqlite3.Connection):
    """Adiciona colunas novas em bancos criados por versões antigas do código."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(items)")}
    if cols and "story_id" not in cols:
        conn.execute("ALTER TABLE items ADD COLUMN story_id INTEGER")


def count_items(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]


def save_items(conn: sqlite3.Connection, items: list[dict]) -> list[dict]:
    """Insere as notícias e devolve só as que eram novas."""
    now = datetime.now(timezone.utc).isoformat()
    new = []
    with conn:  # transação: ou grava tudo, ou nada
        for it in items:
            cur = conn.execute(
                """INSERT OR IGNORE INTO items
                   (url, title, source, published_at, fetched_at, summary_raw, cve_ids)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (it["url"], it["title"], it["source"], it["published_at"],
                 now, it["summary_raw"], it["cve_ids"]),
            )
            if cur.rowcount == 1:  # 0 = URL já existia, foi ignorada
                new.append(it)
    return new
