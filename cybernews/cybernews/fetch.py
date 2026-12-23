"""Baixa os feeds RSS e transforma cada notícia num dicionário simples."""

import html
import re
import tomllib
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import feedparser

# Identificação genérica: alguns sites (ex: Reddit) bloqueiam o User-Agent padrão do Python.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) cybernews-rss-reader/0.1"
TIMEOUT = 15  # segundos; um site lento não pode travar o resto

CVE_RE = re.compile(r"CVE-\d{4}-\d{4,7}", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")


def load_feeds(path: Path) -> list[dict]:
    with open(path, "rb") as f:
        return tomllib.load(f)["feed"]


def clean_html(text: str) -> str:
    """Remove tags HTML e espaços extras do resumo do RSS."""
    text = TAG_RE.sub(" ", text or "")
    text = html.unescape(text)
    return " ".join(text.split())


def parse_date(entry) -> str | None:
    """Converte a data do RSS (vários formatos) para ISO 8601 em UTC."""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    return datetime(*parsed[:6], tzinfo=timezone.utc).isoformat()


def fetch_feed(feed: dict) -> list[dict]:
    """Baixa um feed e devolve a lista de notícias. Lança exceção se falhar."""
    req = urllib.request.Request(feed["url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read()

    parsed = feedparser.parse(raw)
    items = []
    for entry in parsed.entries:
        url = entry.get("link")
        title = clean_html(entry.get("title", ""))
        if not url or not title:
            continue
        summary = clean_html(entry.get("summary", ""))
        cves = sorted({c.upper() for c in CVE_RE.findall(f"{title} {summary}")})
        items.append({
            "url": url,
            "title": title,
            "source": feed["name"],
            "published_at": parse_date(entry),
            "summary_raw": summary[:2000],
            "cve_ids": ",".join(cves),
        })
    return items


def fetch_all(feeds: list[dict]) -> tuple[list[dict], list[str]]:
    """Baixa todos os feeds. Um feed com erro não derruba os outros."""
    all_items, errors = [], []
    for feed in feeds:
        try:
            all_items.extend(fetch_feed(feed))
        except Exception as e:  # rede, timeout, HTML no lugar de XML...
            errors.append(f"{feed['name']}: {e}")
    return all_items, errors
