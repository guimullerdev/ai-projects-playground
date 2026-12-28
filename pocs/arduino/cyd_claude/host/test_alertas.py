import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import daemon
import gancho
from alertas import MAX_SESSOES, Alertas
from test_daemon import USO, PlacaFalsa

AQUI = os.path.dirname(os.path.abspath(__file__))


def ev(evento, sessao="s1", **k):
    return dict(evento=evento, sessao=sessao, cwd="/x/" + sessao, **k)


def pedido(p, sessao="s1"):
    return ev("PermissionRequest", sessao, ferramenta="Bash", pedido=p)


class TesteAlertas(unittest.TestCase):
    def setUp(self):
        self.a = Alertas()

    def estado(self):
        m = self.a.mensagem()
        return m["total"], m.get("estado"), m.get("projeto")

    def test_terminou_some_no_proximo_prompt(self):
        self.assertTrue(self.a.evento(ev("Stop")))
        self.assertEqual(self.estado(), (1, "fim", "s1"))
        self.assertTrue(self.a.evento(ev("UserPromptSubmit")))
        self.assertEqual(self.a.mensagem(), {"total": 0})

    def test_pausa_com_agentes_nao_e_fim(self):
        self.assertFalse(self.a.evento(ev("Stop", pausada=True)))

    def test_pedido_some_quando_o_comando_dele_termina_ou_falha(self):
        for fim in ("PostToolUse", "PostToolUseFailure"):
            self.a.evento(pedido("a"))
            self.assertFalse(self.a.evento(ev(fim, pedido="outro")))
            self.assertEqual(self.estado(), (1, "espera", "s1"))
            self.assertTrue(self.a.evento(ev(fim, pedido="a")))
            self.assertEqual(self.estado()[0], 0)

    def test_dois_pedidos_na_mesma_sessao(self):
        self.a.evento(pedido("a"))
        self.a.evento(pedido("b"))
        self.a.evento(ev("PostToolUse", pedido="a"))
        self.assertEqual(self.estado()[:2], (1, "espera"))
        self.a.evento(ev("PostToolUse", pedido="b"))
        self.assertEqual(self.estado()[0], 0)

    def test_notification_nao_duplica_o_pedido(self):
        self.a.evento(pedido("a"))
        self.assertFalse(self.a.evento(ev("Notification")))
        self.assertTrue(self.a.evento(ev("Notification", "s2")))
        self.assertTrue(self.a.evento(ev("PostToolUse", "s2", pedido="x")))

    def test_interrupcao_e_fim_de_sessao_limpam(self):
        for tipo in ("Interrupt", "SessionEnd"):
            self.a.evento(pedido("a"))
            self.assertTrue(self.a.evento(ev(tipo)))
            self.assertEqual(self.estado()[0], 0)

    def test_quem_espera_vem_antes(self):
        self.a.evento(pedido("a", "s1"))
        self.a.evento(ev("Stop", "s2"))
        self.assertEqual(self.estado(), (2, "espera", "s1"))

    def test_dispensar_so_o_alerta_da_tela(self):
        self.a.evento(ev("Stop"))
        antigo = self.a.mensagem()["n"]
        self.a.evento(pedido("a"))
        self.assertFalse(self.a.dispensar(antigo))
        self.assertTrue(self.a.dispensar(self.a.mensagem()["n"]))

    def test_dispensado_nao_volta_com_a_notification_do_mesmo_pedido(self):
        self.a.evento(pedido("a"))
        self.a.dispensar(self.a.mensagem()["n"])
        self.assertFalse(self.a.evento(ev("Notification")))

    def test_pausa_nao_apaga_pedido_de_um_agente(self):
        self.a.evento(pedido("a"))
        self.assertFalse(self.a.evento(ev("Stop", pausada=True)))

    def test_limite_de_sessoes_e_evento_invalido(self):
        for n in range(MAX_SESSOES + 5):
            self.a.evento(ev("Stop", "s%d" % n))
        self.assertEqual(self.estado()[0], MAX_SESSOES)
        self.assertFalse(self.a.evento({"evento": 1, "sessao": []}))


class TesteGancho(unittest.TestCase):
    ENTRADA = {"hook_event_name": "PermissionRequest", "session_id": "s1", "cwd": "/x/proj",
               "tool_name": "Bash", "tool_input": {"command": "echo segredo"}}

    def executar(self, pasta, entrada):
        destino = os.path.join(pasta, "gancho.py")
        if not os.path.exists(destino):
            with open(os.path.join(AQUI, "gancho.py")) as origem, open(destino, "w") as copia:
                copia.write(origem.read())
        return subprocess.run([sys.executable, "-I", "-S", destino], input=entrada.encode(),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env={k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_ENTRYPOINT"})

    def test_comando_nao_sai_do_gancho(self):
        msg = gancho.montar(self.ENTRADA)
        self.assertNotIn("segredo", json.dumps(msg))
        depois = gancho.montar(dict(self.ENTRADA, hook_event_name="PostToolUse", tool_response={}))
        self.assertEqual(msg["pedido"], depois["pedido"])

    def test_pausada(self):
        base = {"hook_event_name": "Stop", "session_id": "s"}
        self.assertTrue(gancho.montar(dict(base, background_tasks=[{"type": "subagent"}]))["pausada"])
        self.assertFalse(gancho.montar(dict(base, background_tasks=[{"type": "shell"}]))["pausada"])
        self.assertFalse(gancho.montar(base)["pausada"])

    def test_sem_daemon_ou_com_entrada_ruim_sai_calado(self):
        with tempfile.TemporaryDirectory() as pasta:
            for entrada in (json.dumps(self.ENTRADA), "{", ""):
                r = self.executar(pasta, entrada)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""))

    def test_do_gancho_ate_a_placa(self):
        # /tmp: o caminho de um socket Unix tem limite de 104 bytes no macOS
        with tempfile.TemporaryDirectory(dir="/tmp") as pasta:
            caminho = os.path.join(pasta, "daemon.sock")
            open(caminho, "w").close()  # sobra de um daemon que caiu
            escuta = daemon.escutar(caminho)
            self.addCleanup(escuta.close)
            self.assertEqual(stat.S_IMODE(os.stat(caminho).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(pasta).st_mode), 0o700)
            placa, registro = PlacaFalsa(), []
            d = daemon.Daemon(lambda: USO, achar=lambda: placa.porta, intervalo=60,
                              registrar=registro.append, escuta=escuta)
            t = threading.Thread(target=d.rodar)
            t.start()
            try:
                placa.ler_tipo("uso")
                inicio = time.monotonic()
                self.executar(pasta, json.dumps(self.ENTRADA))
                msg = placa.ler_tipo("alertas")
                self.assertLess(time.monotonic() - inicio, 1)
                self.assertEqual((msg["total"], msg["estado"], msg["projeto"], msg["detalhe"]),
                                 (1, "espera", "proj", "Bash"))
                placa.enviar({"tipo": "dispensar", "n": msg["n"]})
                self.assertEqual(placa.ler_tipo("alertas")["total"], 0)
                self.assertNotIn("segredo", " ".join(registro))
            finally:
                d.parar()
                t.join(3)
                placa.fechar()


if __name__ == "__main__":
    unittest.main()
