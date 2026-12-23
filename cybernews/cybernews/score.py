"""Pontuação: decide o que é importante.

Sinais usados:
  - CISA KEV   -> o CVE está sendo explorado de verdade (sinal mais forte)
  - EPSS       -> probabilidade do CVE ser explorado nos próximos 30 dias
  - Multi-fonte-> várias fontes falando da mesma história = história grande
  - Palavras-chave do rules.toml

Se KEV ou EPSS estiverem fora do ar, o score é calculado sem eles (camada 0 nunca quebra).
"""

import json
import re
import sqlite3
import time
import tomllib
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .fetch import TIMEOUT, USER_AGENT

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
EPSS_URL = "https://api.first.org/data/v1/epss?cve="
KEV_MAX_AGE = 12 * 3600       # baixa o KEV de novo a cada 12h
EPSS_MAX_AGE = 24 * 3600      # EPSS é atualizado 1x por dia
WINDOW_HOURS = 48             # notícia mais velha que isso não pontua, não notifica e é apagada

STOPWORDS = {
    "with", "that", "after", "from", "into", "over", "this", "their", "about", "amid",
    "hackers", "hacker", "attack", "attacks", "attackers", "flaw", "flaws", "critical",
    "warns", "security", "data", "vulnerability", "vulnerabilities", "users", "could",
    "allow", "lets", "using", "target", "targets", "new", "more", "than", "have",
}
WORD_RE = re.compile(r"[a-z0-9][a-z0-9\-\.]{3,}")


# ---------- fontes externas (com cache) ----------

def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.load(resp)


def load_kev(cache: Path) -> tuple[set[str], str | None]:
    """Devolve (conjunto de CVEs no KEV, aviso de erro ou None)."""
    stale = not cache.exists() or time.time() - cache.stat().st_mtime > KEV_MAX_AGE
    warning = None
    if stale:
        try:
            data = _get_json(KEV_URL)
            cache.write_text(json.dumps(data))
        except Exception as e:
            warning = f"KEV indisponível ({e}), usando cache antigo" if cache.exists() \
                else f"KEV indisponível ({e}), pontuando sem ele"
    if not cache.exists():
        return set(), warning
    data = json.loads(cache.read_text())
    return {v["cveID"].upper() for v in data["vulnerabilities"]}, warning


def load_epss(conn: sqlite3.Connection, cves: set[str]) -> tuple[dict[str, float], str | None]:
    """Busca EPSS só dos CVEs que não estão no cache (ou estão velhos)."""
    conn.execute("CREATE TABLE IF NOT EXISTS epss (cve TEXT PRIMARY KEY, score REAL, fetched_at REAL)")
    now = time.time()
    cached = {r[0]: (r[1], r[2]) for r in conn.execute("SELECT cve, score, fetched_at FROM epss")}
    missing = [c for c in cves if c not in cached or now - cached[c][1] > EPSS_MAX_AGE]

    warning = None
    for i in range(0, len(missing), 50):  # a API aceita vários CVEs por chamada
        chunk = missing[i:i + 50]
        try:
            data = _get_json(EPSS_URL + ",".join(chunk))["data"]
        except Exception as e:
            warning = f"EPSS indisponível ({e}), usando o que tem em cache"
            break
        found = {d["cve"].upper(): float(d["epss"]) for d in data}
        with conn:
            for c in chunk:  # CVE sem EPSS (muito novo) fica 0.0, para não perguntar de novo já
                conn.execute("INSERT OR REPLACE INTO epss VALUES (?, ?, ?)", (c, found.get(c, 0.0), now))
                cached[c] = (found.get(c, 0.0), now)
    return {c: v[0] for c, v in cached.items()}, warning


# ---------- agrupamento por história ----------

def _tokens(title: str) -> set[str]:
    words = WORD_RE.findall(title.lower())
    # corta em 6 letras: "australia"/"australian" e "breach"/"breaches" viram a mesma coisa
    return {w[:6] for w in words if w not in STOPWORDS}


def cluster(items: list[sqlite3.Row]) -> dict[int, int]:
    """Agrupa notícias da mesma história. Devolve {id_da_noticia: id_do_grupo}.

    Duas notícias são a mesma história se compartilham um CVE, ou se compartilham
    2+ palavras "raras" (que aparecem em poucas notícias da janela, ex: "fortra", "agco").
    """
    toks = {it["id"]: _tokens(it["title"]) for it in items}
    df: dict[str, int] = {}
    for ts in toks.values():
        for t in ts:
            df[t] = df.get(t, 0) + 1
    rare = {i: {t for t in ts if df[t] <= 3} for i, ts in toks.items()}
    cves = {it["id"]: set(filter(None, (it["cve_ids"] or "").split(","))) for it in items}

    # union-find: cada notícia começa no próprio grupo; juntamos os pares parecidos
    parent = {it["id"]: it["id"] for it in items}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ids = list(parent)
    for a_i, a in enumerate(ids):
        for b in ids[a_i + 1:]:
            if cves[a] & cves[b] or len(rare[a] & rare[b]) >= 2:
                ra, rb = find(a), find(b)
                parent[max(ra, rb)] = min(ra, rb)  # a raiz é sempre o menor id
    return {i: find(i) for i in ids}


# ---------- pontuação ----------

def load_rules(path: Path) -> tuple[dict, list[dict]]:
    """Devolve (config geral: threshold, max_per_day; lista de regras compiladas)."""
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    rules = []
    for r in cfg["rule"]:
        rx = re.compile("|".join(r"\b" + re.escape(p) for p in r["patterns"]), re.IGNORECASE)
        rules.append({"name": r["name"], "points": r["points"], "rx": rx})
    levels = cfg["levels"]
    settings = {"threshold": levels["medio"], "levels": levels, "max_per_day": cfg.get("max_per_day", 3),
                "max_per_run": cfg.get("max_per_run", 3)}
    return settings, rules


def score_recent(conn: sqlite3.Connection, rules: list[dict], kev_cache: Path) -> list[str]:
    """(Re)calcula o score das notícias da janela e grava no banco. Devolve avisos."""
    since = (datetime.now(timezone.utc) - timedelta(hours=WINDOW_HOURS)).isoformat()
    items = conn.execute(
        "SELECT * FROM items WHERE COALESCE(published_at, fetched_at) >= ?", (since,)
    ).fetchall()
    if not items:
        return []

    warnings = []
    kev, w = load_kev(kev_cache)
    if w: warnings.append(w)
    all_cves = {c for it in items for c in (it["cve_ids"] or "").split(",") if c}
    epss, w = load_epss(conn, all_cves)
    if w: warnings.append(w)

    groups = cluster(items)
    sources_per_group: dict[int, set[str]] = {}
    for it in items:
        sources_per_group.setdefault(groups[it["id"]], set()).add(it["source"])

    with conn:
        for it in items:
            score, reasons = 0, []
            cves = [c for c in (it["cve_ids"] or "").split(",") if c]

            in_kev = [c for c in cves if c in kev]
            if in_kev:
                score += 50
                reasons.append(f"KEV {in_kev[0]} +50")

            best = max((epss.get(c, 0.0) for c in cves), default=0.0)
            if best >= 0.5:
                score += 30; reasons.append(f"EPSS {best:.2f} +30")
            elif best >= 0.1:
                score += 15; reasons.append(f"EPSS {best:.2f} +15")

            n_sources = len(sources_per_group[groups[it["id"]]])
            if n_sources > 1:
                pts = min(15 * (n_sources - 1), 45)
                score += pts; reasons.append(f"{n_sources} fontes +{pts}")

            for r in rules:
                if r["rx"].search(it["title"]):
                    score += r["points"]
                    reasons.append(f"{r['name']} {r['points']:+d}")

            conn.execute(
                "UPDATE items SET score = ?, score_reasons = ?, story_id = ? WHERE id = ?",
                (score, ", ".join(reasons), groups[it["id"]], it["id"]),
            )
    return warnings
