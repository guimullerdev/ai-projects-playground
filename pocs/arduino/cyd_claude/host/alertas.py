"""Decide quais alertas aparecem na placa a partir dos eventos das sessoes."""
import time
from datetime import datetime

from medidor import ascii_puro, nome_projeto

MAX_SESSOES = 20
SILENCIO = 10.0  # a Notification do mesmo pedido chega uns 6 s depois dele


class Alertas:
    def __init__(self):
        self.sessoes = {}  # sessao -> alerta
        self.numero = 0
        self.silencio = {}  # sessao -> ate quando ignorar Notification

    def _novo(self, msg, estado, detalhe="", pedidos=()):
        self.numero += 1
        self.sessoes.pop(msg["sessao"], None)
        self.sessoes[msg["sessao"]] = {
            "n": self.numero, "estado": estado, "detalhe": detalhe, "pedidos": list(pedidos),
            "projeto": nome_projeto(msg.get("cwd")), "hora": datetime.now().strftime("%H:%M"),
        }
        while len(self.sessoes) > MAX_SESSOES:
            del self.sessoes[next(iter(self.sessoes))]

    def evento(self, msg):
        """Aplica um evento do gancho. Retorna True se os alertas mudaram."""
        antes = self.numero, len(self.sessoes)
        tipo, sessao = msg.get("evento"), msg.get("sessao")
        if not isinstance(tipo, str) or not isinstance(sessao, str):
            return False
        atual = self.sessoes.get(sessao)
        esperando = atual is not None and atual["estado"] == "espera"
        if tipo == "PermissionRequest":
            pedidos = [p for p in (atual["pedidos"] if esperando else []) if p != msg.get("pedido")]
            pedidos.append(msg.get("pedido"))
            self._novo(msg, "espera", str(msg.get("ferramenta") or ""), pedidos)
        elif tipo == "Notification":
            if not esperando and time.monotonic() >= self.silencio.pop(sessao, 0):  # pedidos sem PermissionRequest, como acesso a rede
                self._novo(msg, "espera")
        elif tipo in ("PostToolUse", "PostToolUseFailure"):
            if esperando and (msg.get("pedido") in atual["pedidos"] or not atual["pedidos"]):
                self.resolver(sessao, msg.get("pedido"))
        elif tipo == "Stop" and msg.get("pausada"):
            pass
        elif tipo == "Stop":
            self._novo(msg, "fim")
        elif tipo == "StopFailure":
            self._novo(msg, "erro")
        elif tipo in ("UserPromptSubmit", "Interrupt", "SessionEnd"):
            self.sessoes.pop(sessao, None)
        return (self.numero, len(self.sessoes)) != antes

    def resolver(self, sessao, pedido):
        """O pedido foi respondido: o alerta some quando nao resta nenhum outro na sessao."""
        atual = self.sessoes.get(sessao)
        if atual is None or atual["estado"] != "espera":
            return
        atual["pedidos"] = [p for p in atual["pedidos"] if p != pedido]
        if not atual["pedidos"]:
            del self.sessoes[sessao]

    def dispensar_sessao(self, sessao):
        self.sessoes.pop(sessao, None)
        self.silencio[sessao] = time.monotonic() + SILENCIO

    def dispensar(self, n):
        """Fecha o alerta n. Um toque atrasado nao fecha o alerta que entrou no lugar."""
        for sessao, alerta in self.sessoes.items():
            if alerta["n"] == n:
                self.dispensar_sessao(sessao)
                return True
        return False

    def mensagem(self):
        """O alerta a mostrar: quem espera vem antes de quem terminou; depois, o mais recente."""
        if not self.sessoes:
            return {"total": 0}
        a = max(self.sessoes.values(), key=lambda a: (a["estado"] == "espera", a["n"]))
        return {"total": len(self.sessoes), "n": a["n"], "estado": a["estado"], "hora": a["hora"],
                "projeto": ascii_puro(a["projeto"])[:34], "detalhe": ascii_puro(a["detalhe"])[:26]}
