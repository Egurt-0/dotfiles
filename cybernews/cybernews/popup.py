"""Processo de um pop-up: mostra, ESPERA você clicar, e executa a ação do botão.

Roda separado do main.py (via systemd-run), porque esperar o clique pode levar horas
e o main.py precisa terminar. Recebe tudo pronto num JSON.

Tratamento de erro ao clicar numa IA:
  1. testa se o site responde (até CHECK_TIMEOUT s) antes de abrir o navegador
  2. se não responder, ou o programa não abrir: UM pop-up de erro, curto e sem som,
     com as outras IAs como alternativa. Nada de página de erro no navegador.
Erros também vão para o journal (journalctl --user -t cybernews-popup).

Só usa a biblioteca padrão e não importa nada do projeto: é pequeno de propósito.
"""

import json
import subprocess
import sys
import urllib.error
import urllib.request

CHECK_TIMEOUT = 4    # segundos para considerar o site fora do ar
LAUNCH_GRACE = 5     # se o programa morrer com erro dentro disso, avisamos


def log(msg: str):
    print(msg, file=sys.stderr, flush=True)  # vai pro journal da unidade do pop-up


def site_is_up(url: str) -> tuple[bool, str]:
    """Qualquer resposta HTTP (até 403/404) prova que há conexão. Só falha de rede conta."""
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    try:
        urllib.request.urlopen(req, timeout=CHECK_TIMEOUT)
        return True, ""
    except urllib.error.HTTPError:
        return True, ""                       # o servidor respondeu, mesmo que com erro
    except urllib.error.URLError as e:
        return False, str(e.reason)           # DNS, recusado, sem internet...
    except TimeoutError:
        return False, f"sem resposta em {CHECK_TIMEOUT}s"
    except Exception as e:
        return False, str(e)


def launch(argv: list[str]) -> str | None:
    """Abre o programa. Devolve None se deu certo, ou a mensagem de erro."""
    try:
        proc = subprocess.Popen(argv, start_new_session=True,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    except OSError as e:
        return f"não consegui executar {argv[0]}: {e.strerror}"
    try:
        code = proc.wait(timeout=LAUNCH_GRACE)
    except subprocess.TimeoutExpired:
        return None                           # ainda rodando = abriu normalmente
    if code != 0:
        err = (proc.stderr.read() or b"").decode(errors="replace").strip().splitlines()
        return f"{argv[0]} saiu com erro {code}" + (f": {err[-1]}" if err else "")
    return None


def show_and_wait(base_cmd, title, body, actions) -> str:
    """Mostra o pop-up com botões e devolve a key clicada ('' se fechou/expirou)."""
    cmd = list(base_cmd) + ["--wait"]
    cmd += [f"--action={a['key']}={a['label']}" for a in actions]
    result = subprocess.run(cmd + [title, body], capture_output=True, text=True)
    return result.stdout.strip()


def show_error(problem: str, detail: str, alternatives: list[dict], failed_key: str):
    """Pop-up de erro discreto. Botões = as outras ações, para tentar outra IA."""
    log(f"erro: {problem} ({detail})")
    alts = [a for a in alternatives if a["key"] != failed_key]
    cmd = ["notify-send", "--app-name=cybernews", "--urgency=normal", "--icon=dialog-error",
           "--expire-time=15000", "--hint=boolean:suppress-sound:true"]
    clicked = show_and_wait(cmd, f"⚠ {problem}", f"<i>{detail}</i>\nTentar outra opção?", alts)
    run_action(next((a for a in alts if a["key"] == clicked), None), alts)


def run_action(action: dict | None, all_actions: list[dict]):
    if action is None:
        return
    check = action.get("check")
    if check:
        up, why = site_is_up(check)
        if not up:
            host = check.split("//", 1)[-1]
            show_error(f"{action['label']} indisponível", f"Não consegui conectar a {host}: {why}",
                       all_actions, action["key"])
            return
    err = launch(action["argv"])
    if err:
        show_error(f"Não consegui abrir {action['label']}", err, all_actions, action["key"])


def main():
    payload = json.loads(sys.argv[1])
    actions = payload["actions"]
    buttons = list(actions)
    # clicar no corpo do pop-up (ação "default") = abrir a notícia
    opener = next((a for a in actions if a["key"] == "open"), None)
    if opener:
        buttons.append({**opener, "key": "default", "label": "Abrir"})

    clicked = show_and_wait(payload["notify_cmd"], payload["title"], payload["body"], buttons)
    run_action(next((a for a in buttons if a["key"] == clicked), None), actions)


if __name__ == "__main__":
    main()
