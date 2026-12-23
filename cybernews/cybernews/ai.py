"""Monta os botões do pop-up: "Abrir notícia" + perguntar às IAs configuradas no ai.toml."""

import shutil
import tomllib
import urllib.parse
from pathlib import Path

AI_FILE = Path(__file__).resolve().parent.parent / "ai.toml"


def _safe_url(url: str) -> bool:
    """Só http/https. Um feed malicioso poderia mandar file:// ou outro esquema estranho
    para o xdg-open abrir com algum programa local."""
    return urllib.parse.urlparse(url).scheme in ("http", "https")


def build_actions(item) -> list[dict]:
    """Devolve [{"key", "label", "argv"}] — argv é o comando que roda ao clicar."""
    actions = []
    if _safe_url(item["url"]):
        actions.append({"key": "open", "label": "Abrir notícia", "argv": ["xdg-open", item["url"]]})

    if not AI_FILE.exists():
        return actions
    with open(AI_FILE, "rb") as f:
        cfg = tomllib.load(f)

    prompt = cfg["prompt"].format(
        title=item["title"], source=item["source"], url=item["url"],
        reasons=item["score_reasons"] or "-", contexto=cfg.get("contexto", ""),
    ).strip()

    for name in cfg.get("buttons", []):
        p = cfg["providers"].get(name)
        if not p:
            continue
        check = None
        if "url" in p:
            argv = ["xdg-open", p["url"].format(q=urllib.parse.quote(prompt))]
            u = urllib.parse.urlparse(p["url"])
            check = f"{u.scheme}://{u.netloc}"   # o popup.py testa se responde antes de abrir
        elif "command" in p:
            argv = [a.replace("{prompt}", prompt) for a in p["command"]]
            if not shutil.which(argv[0]):  # programa não instalado: sem botão
                continue
        else:
            continue
        actions.append({"key": f"ai-{name}", "label": p["label"], "argv": argv, "check": check})
    return actions
