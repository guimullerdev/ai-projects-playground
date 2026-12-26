"""Hook do Claude Code: avisa o daemon do CYD sobre um evento da sessao.

Nunca atrapalha o Claude: sai sempre com codigo 0, sem saida, mesmo com o daemon desligado.
O comando pedido nao sai daqui, so um resumo (hash) que permite saber quando ele terminou.
"""
import json
import os
import sys

ESPERA = 0.2


def montar(entrada):
    """Extrai do evento so o que o daemon precisa."""
    msg = {
        "evento": entrada["hook_event_name"],
        "sessao": entrada["session_id"],
        "cwd": entrada.get("cwd") or "",
    }
    if entrada.get("tool_name"):
        import hashlib
        pedido = json.dumps([entrada["tool_name"], entrada.get("tool_input")], sort_keys=True)
        msg["ferramenta"] = entrada["tool_name"]
        msg["pedido"] = hashlib.sha256(pedido.encode()).hexdigest()[:16]
    if entrada["hook_event_name"] == "Stop":
        # Com agentes em andamento a sessao so fez uma pausa: ela continua sozinha depois.
        msg["pausada"] = any(t.get("type") in ("subagent", "workflow", "teammate")
                             for t in entrada.get("background_tasks") or [])
    return msg


def main():
    msg = montar(json.load(sys.stdin))
    import socket
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(ESPERA)
    s.connect(os.path.join(os.path.dirname(os.path.abspath(__file__)), "daemon.sock"))
    s.sendall(json.dumps(msg).encode() + b"\n")
    s.close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # sem daemon, o Claude segue normalmente
