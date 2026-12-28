"""Hook do Claude Code: avisa o daemon do CYD e, em pedidos de permissao, espera a resposta da placa.

Nunca atrapalha o Claude: sai sempre com codigo 0. So imprime algo quando a placa decide; em qualquer
falha ou demora sai calado, e vale a janela normal do Mac.
"""
import json
import os
import sys

ESPERA = 0.2
ESPERA_RESPOSTA = 24 * 3600 + 5  # o daemon desiste 5 s antes; o limite do hook vence 5 s depois
ENTRADA_MAX = 12000
SO_ALERTA = ("AskUserQuestion", "ExitPlanMode")
COM_JANELA = ("cli", "claude-desktop")  # sem alguem olhando, como no claude -p, nao ha por que esperar


def montar(entrada, origem=None):
    """Extrai do evento so o que o daemon precisa."""
    evento = entrada["hook_event_name"]
    msg = {"evento": evento, "sessao": entrada["session_id"], "cwd": entrada.get("cwd") or ""}
    if entrada.get("tool_name"):
        import hashlib
        pedido = json.dumps([entrada["tool_name"], entrada.get("tool_input")], sort_keys=True)
        msg["ferramenta"] = entrada["tool_name"]
        msg["pedido"] = hashlib.sha256(pedido.encode()).hexdigest()[:16]
        if evento == "PermissionRequest" and origem in COM_JANELA and entrada["tool_name"] not in SO_ALERTA:
            msg["espera"] = True
            # Grande demais para a tela de qualquer jeito: segue sem o texto e nao podera ser aprovado la.
            msg["entrada"] = entrada.get("tool_input") if len(pedido) <= ENTRADA_MAX else None
    if evento == "Stop":
        # Com agentes em andamento a sessao so fez uma pausa: ela continua sozinha depois.
        msg["pausada"] = any(t.get("type") in ("subagent", "workflow", "teammate")
                             for t in entrada.get("background_tasks") or [])
    return msg


def resposta(linha):
    """Converte a resposta do daemon na decisao do hook, ou None."""
    decisao = json.loads(linha).get("decisao")
    if decisao == "allow":
        escolha = {"behavior": "allow"}
    elif decisao == "deny":
        escolha = {"behavior": "deny", "message": "O usuario negou este pedido pela placa."}
    else:
        return None
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": escolha}})


def esperar(s):
    """Espera a resposta. Desiste se o Claude fechar: ninguem mais le a saida do gancho."""
    import select
    vigia = select.poll()
    vigia.register(s, select.POLLIN)
    vigia.register(1, select.POLLHUP)  # no macOS, com 0 ele nunca avisa
    while True:
        prontos = dict(vigia.poll(ESPERA_RESPOSTA * 1000))
        if s.fileno() in prontos:
            return True
        if prontos.get(1, 0) & select.POLLNVAL:  # saida que nao da para vigiar, como /dev/null
            vigia.unregister(1)
        else:
            return False


def main():
    msg = montar(json.load(sys.stdin), os.environ.get("CLAUDE_CODE_ENTRYPOINT"))
    import socket
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(ESPERA)
    s.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "daemon.sock"))
    s.sendall(json.dumps(msg).encode() + b"\n")
    if msg.get("espera"):
        if not esperar(s):
            return
        recebido = b""
        while b"\n" not in recebido and len(recebido) < 1000:
            pedaco = s.recv(1000)
            if not pedaco:
                return  # o daemon fechou sem decidir
            recebido += pedaco
        saida = resposta(recebido.partition(b"\n")[0])
        if saida:
            print(saida, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # sem daemon, o Claude segue normalmente
