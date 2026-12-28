"""Quais sessoes estao no meio de um turno, com ou sem subagentes."""
ESQUECER = 30 * 60.0  # sem nenhum sinal por esse tempo, a sessao deve ter sido fechada a forca


class Atividade:
    def __init__(self):
        self.sessoes = {}  # sessao -> ultimo sinal

    def evento(self, msg, agora):
        tipo, sessao = msg.get("evento"), msg["sessao"]
        if tipo in ("StopFailure", "Interrupt", "SessionEnd") or (tipo == "Stop" and not msg.get("pausada")):
            self.sessoes.pop(sessao, None)
        elif tipo in ("UserPromptSubmit", "PermissionRequest", "PostToolUse", "PostToolUseFailure", "Stop"):
            self.sessoes[sessao] = agora  # Stop com pausa: os subagentes seguem trabalhando

    def total(self, agora, paradas=()):
        """Sessoes trabalhando, sem contar as paradas a espera do usuario."""
        self.sessoes = {s: t for s, t in self.sessoes.items() if agora - t < ESQUECER}
        return len(self.sessoes.keys() - set(paradas))
