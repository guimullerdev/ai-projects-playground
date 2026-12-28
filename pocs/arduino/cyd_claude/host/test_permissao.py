import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import daemon
import gancho
import permissao
from test_daemon import USO, PlacaFalsa

AQUI = os.path.dirname(os.path.abspath(__file__))


class TesteTexto(unittest.TestCase):
    def completo(self, entrada, ferramenta="Bash"):
        return permissao.montar_texto(ferramenta, entrada)[2]

    def test_mostra_todos_os_campos(self):
        linhas, tamanho, completo = permissao.montar_texto(
            "Bash", {"command": "rm -rf build", "run_in_background": True})
        self.assertEqual((linhas, tamanho, completo),
                         (["Bash", "command: rm -rf build", "run_in_background: true"], 2, True))

    def test_nada_se_perde_quando_e_completo(self):
        for n in range(1, 420):
            comando = ("abc def;" * 60)[:n]
            linhas, tamanho, completo = permissao.montar_texto("Bash", {"command": comando})
            colunas, maximo = {t: (c, l) for t, c, l in permissao.FORMATOS}[tamanho]
            self.assertLessEqual(len(linhas), maximo)
            self.assertTrue(all(len(l) <= colunas for l in linhas))
            if completo:
                self.assertEqual("".join(linhas), "Bashcommand: " + comando)
            else:
                self.assertGreater(n, 300)

    def test_nao_aprova_o_que_nao_da_para_ler(self):
        for ruim in ("a" * 500, "echo ação", "echo a\nrm -rf b", "echo a\x1b[2K", "echo \u202e", "a\tb"):
            self.assertFalse(self.completo({"command": ruim}), repr(ruim))
        self.assertFalse(self.completo({"command": "ls", "outro": "ação"}))
        self.assertFalse(self.completo({"command": "ls", "description": "ação"}, "OutraFerramenta"))
        self.assertFalse(self.completo(None))
        self.assertFalse(self.completo({"a": "b"}, "ferramenta_ção"))
        self.assertTrue(self.completo({"command": "ls -la ~/x && echo 'ok' > \"a b\""}))

    def test_descricao_do_bash_nao_impede_aprovar(self):
        for descricao, esperado in (("Cria a pasta de produção", ["Bash", "command: ls", "(Cria a pasta de producao)"]),
                                    ("x" * 900, ["Bash", "command: ls"]), (7, ["Bash", "command: ls"])):
            linhas, _, completo = permissao.montar_texto("Bash", {"command": "ls", "description": descricao})
            self.assertEqual((linhas, completo), (esperado, True))
        self.assertFalse(self.completo({"command": "echo ç", "description": "ok"}))

    def test_mensagem_sempre_cabe_na_placa(self):
        for c in ('"' * 390, "\\" * 390, "é" * 5000):
            p = permissao.Permissoes()
            for _ in range(permissao.MAX_FILA):
                p.adicionar({"sessao": "s", "ferramenta": "Bash", "cwd": '/"' * 200, "entrada": {"command": c}}, None, 0)
            for aberto in (None, p.fila[0]["r"]):
                p.abrir(aberto)
                self.assertLess(len(json.dumps(p.mensagem("/Users/a"), separators=(",", ":"))), daemon.LINHA_MAX - 50)

    def test_pasta(self):
        self.assertEqual(permissao.encurtar_pasta("/Users/a/x", "/Users/a"), "~/x")
        self.assertEqual(permissao.encurtar_pasta("/Users/ab/x", "/Users/a"), "/Users/ab/x")
        longa = permissao.encurtar_pasta("/y" * 60 + "/fim", "/Users/a")
        self.assertEqual((len(longa), longa[:3], longa[-4:]), (52, "...", "/fim"))


class TesteFila(unittest.TestCase):
    def setUp(self):
        self.p = permissao.Permissoes()

    def pedir(self, comando="ls", ferramenta="Bash", agora=0.0):
        return self.p.adicionar({"sessao": "s", "pedido": comando, "ferramenta": ferramenta,
                                 "entrada": {"command": comando}}, None, agora)

    def test_so_responde_ao_que_esta_na_tela(self):
        a, b, _, d = [self.pedir(c) for c in "abcd"]
        self.assertIsNone(self.p.responder(d["r"], "allow", 1))  # fora da lista visivel
        self.assertEqual([len(self.p.mensagem("/")["itens"]), self.p.mensagem("/")["total"]], [3, 4])
        self.assertIsNone(self.p.responder("outro", "allow", 1))
        self.assertIsNone(self.p.responder(None, "allow", 1))
        self.assertIs(self.p.responder(a["r"], "allow", 1), a)
        self.assertIsNone(self.p.responder(a["r"], "allow", 1))  # toque repetido
        self.assertIs(self.p.responder(b["r"], "deny", 1), b)
        self.assertIs(self.p.responder(d["r"], "allow", 1), d)

    def test_comando_medio_so_aprova_aberto(self):
        a, b = self.pedir("x" * 250), self.pedir("b")
        self.assertEqual([i["aprovar"] for i in self.p.mensagem("/")["itens"]], [False, True])
        self.assertIsNone(self.p.responder(a["r"], "allow", 1))
        self.p.abrir(a["r"])
        self.assertEqual((self.p.mensagem("/")["tipo"], self.p.mensagem("/")["aprovar"]), ("permissao", True))
        self.p.abrir(None)
        self.assertIsNone(self.p.responder(a["r"], "allow", 1))
        self.p.abrir(a["r"])
        self.assertIs(self.p.responder(a["r"], "allow", 1), a)
        self.assertEqual(self.p.mensagem("/")["tipo"], "pedidos")  # o aberto saiu: volta para a lista

    def test_vencido_ou_cortado_nao_aprova(self):
        a = self.pedir()
        self.assertIsNone(self.p.responder(a["r"], "allow", permissao.VALIDADE))
        c = permissao.Permissoes()
        self.p = c
        cortado = self.pedir("x" * 900)
        self.assertIsNone(c.responder(cortado["r"], "allow", 1))
        c.abrir(cortado["r"])
        self.assertIsNone(c.responder(cortado["r"], "allow", 1))
        self.assertIsNone(c.responder(cortado["r"], "sim", 1))
        self.assertIs(c.responder(cortado["r"], "deny", 1), cortado)

    def test_perguntas_e_fila_cheia_ficam_no_mac(self):
        for ferramenta in permissao.SO_ALERTA:
            self.assertIsNone(self.pedir(ferramenta=ferramenta))
        for _ in range(permissao.MAX_FILA):
            self.assertIsNotNone(self.pedir())
        self.assertIsNone(self.pedir())


class TesteGancho(unittest.TestCase):
    def entrada(self, **k):
        return dict({"hook_event_name": "PermissionRequest", "session_id": "s", "tool_name": "Bash",
                     "tool_input": {"command": "ls"}}, **k)

    def test_so_espera_quando_ha_janela(self):
        for origem in gancho.COM_JANELA:
            self.assertTrue(gancho.montar(self.entrada(), origem)["espera"])
        for origem in (None, "sdk-cli", "sdk-py"):
            self.assertNotIn("espera", gancho.montar(self.entrada(), origem))
        self.assertNotIn("espera", gancho.montar(self.entrada(tool_name="AskUserQuestion"), "cli"))
        self.assertNotIn("espera", gancho.montar(self.entrada(hook_event_name="PostToolUse"), "cli"))

    def test_entrada_enorme_vai_sem_texto(self):
        self.assertIsNone(gancho.montar(self.entrada(tool_input={"command": "x" * 20000}), "cli")["entrada"])

    def test_so_allow_e_deny_viram_decisao(self):
        decisao = lambda r: json.loads(gancho.resposta(r))["hookSpecificOutput"]["decision"]["behavior"]
        self.assertEqual(decisao('{"decisao":"allow"}'), "allow")
        self.assertEqual(decisao('{"decisao":"deny"}'), "deny")
        for r in ('{"decisao":"mac"}', "{}", '{"decisao":true}', '{"decisao":"ALLOW"}'):
            self.assertIsNone(gancho.resposta(r))


class TesteCompleto(unittest.TestCase):
    """Gancho de verdade, daemon de verdade e placa falsa."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.pasta = tmp.name
        with open(os.path.join(AQUI, "gancho.py")) as origem:
            with open(os.path.join(self.pasta, "gancho.py"), "w") as copia:
                copia.write(origem.read())
        escuta = daemon.escutar(os.path.join(self.pasta, "daemon.sock"))
        self.placa, self.registro = PlacaFalsa(), []
        self.d = daemon.Daemon(lambda: USO, achar=lambda: self.placa.porta, intervalo=60,
                               registrar=self.registro.append, reiniciar=lambda fd: None, escuta=escuta)
        t = threading.Thread(target=self.d.rodar)
        t.start()

        def encerrar():
            self.d.parar()
            t.join(3)
            escuta.close()
            try:
                self.placa.fechar()
            except OSError:
                pass  # o teste ja desconectou
        self.addCleanup(encerrar)
        self.placa.ler_tipo("uso")

    def pedir(self, comando="ls", sessao="s1", **k):
        return self.gancho(dict({"hook_event_name": "PermissionRequest", "session_id": sessao, "cwd": "/x/proj",
                                 "tool_name": "Bash", "tool_input": {"command": comando}}, **k))

    def gancho(self, entrada):
        p = subprocess.Popen([sys.executable, "-I", "-S", os.path.join(self.pasta, "gancho.py")],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=dict(os.environ, CLAUDE_CODE_ENTRYPOINT="cli"))
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdout.close(), p.stderr.close()))
        p.stdin.write(json.dumps(entrada).encode())
        p.stdin.close()
        return p

    def saida(self, p, limite=3):
        p.wait(limite)
        self.assertEqual((p.returncode, p.stderr.read()), (0, b""))
        texto = p.stdout.read()
        return json.loads(texto)["hookSpecificOutput"]["decision"]["behavior"] if texto else None

    def tocar(self, msg, decisao):
        self.placa.enviar({"tipo": "decisao", "r": msg["r"], "d": decisao})

    def lista(self, total, limite=3):
        """Le as mensagens ate a lista ter esse total."""
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            msg = self.placa.ler_tipo("pedidos", limite)
            if msg["total"] == total:
                return msg["itens"]
        self.fail("a lista nao chegou a %d" % total)

    def test_aprovar_e_negar(self):
        for decisao in ("allow", "deny"):
            p = self.pedir()
            item, = self.lista(1)
            self.assertEqual((item["linhas"], item["aprovar"]), (["Bash", "command: ls"], True))
            self.assertIsNone(p.poll())
            self.tocar(item, decisao)
            self.assertEqual(self.saida(p, 1), decisao)
            self.assertEqual(self.lista(0), [])

    def test_responde_fora_de_ordem(self):
        a = self.pedir("a")
        self.lista(1)
        b = self.pedir("b", "s2")
        ia, ib = self.lista(2)
        for _ in range(3):  # toque repetido
            self.tocar(ib, "allow")
        self.assertEqual(self.saida(b), "allow")
        self.assertEqual(self.lista(1)[0]["r"], ia["r"])
        time.sleep(0.2)
        self.assertIsNone(a.poll())
        self.tocar(ia, "deny")
        self.assertEqual(self.saida(a), "deny")

    def test_pedido_na_lista_nao_abre_alerta(self):
        p = self.pedir()
        item, = self.lista(1)
        aviso = self.gancho({"hook_event_name": "Notification", "session_id": "s1", "cwd": "/x/proj",
                             "notification_type": "permission_prompt"})
        self.saida(aviso)
        time.sleep(0.2)
        self.assertEqual(self.d.alertas.mensagem()["total"], 0)
        self.tocar(item, "deny")
        self.assertEqual(self.saida(p), "deny")

    def test_atividade_na_placa(self):
        def esperar(n):
            while self.placa.ler_tipo("atividade")["trabalhando"] != n:
                pass
        base = {"session_id": "s1", "cwd": "/x/proj"}
        self.saida(self.gancho(dict(base, hook_event_name="UserPromptSubmit")))
        esperar(1)
        p = self.pedir()
        item, = self.lista(1)
        esperar(0)  # parada a espera da resposta
        self.tocar(item, "allow")
        self.assertEqual(self.saida(p), "allow")
        esperar(1)
        self.saida(self.gancho(dict(base, hook_event_name="Stop")))
        esperar(0)

    def test_pergunta_do_claude_continua_como_alerta(self):
        self.saida(self.pedir(tool_name="AskUserQuestion"))
        while self.placa.ler_tipo("alertas")["total"] != 1:
            pass
        self.assertEqual(self.d.permissoes.fila, [])

    def test_abrir_aprovar_e_voltar(self):
        p = self.pedir("x" * 250)
        item, = self.lista(1)
        self.assertFalse(item["aprovar"])
        self.placa.enviar({"tipo": "abrir", "r": item["r"]})
        self.assertTrue(self.placa.ler_tipo("permissao")["aprovar"])
        self.placa.enviar({"tipo": "fechar"})
        self.lista(1)
        self.tocar(item, "allow")  # a lista nao mostra tudo: nao vale
        self.lista(1)
        self.assertIsNone(p.poll())
        self.placa.enviar({"tipo": "abrir", "r": item["r"]})
        self.tocar(self.placa.ler_tipo("permissao"), "allow")
        self.assertEqual(self.saida(p), "allow")
        self.lista(0)

    def test_cortado_ou_ilegivel_nunca_aprova(self):
        for comando in ("x" * 900, "echo ção", "a\nb"):
            p = self.pedir(comando)
            item, = self.lista(1)
            self.assertFalse(item["aprovar"])
            self.placa.enviar({"tipo": "abrir", "r": item["r"]})
            self.assertFalse(self.placa.ler_tipo("permissao")["aprovar"])
            self.tocar(item, "allow")
            self.placa.ler_tipo("permissao")  # recusado: continua na tela
            self.assertIsNone(p.poll())
            self.tocar(item, "deny")
            self.assertEqual(self.saida(p), "deny")
            self.lista(0)

    def test_prazo_vencido_devolve_ao_mac(self):
        antes, permissao.VALIDADE = permissao.VALIDADE, 0.5
        self.addCleanup(setattr, permissao, "VALIDADE", antes)
        p = self.pedir()
        item, = self.lista(1)
        self.assertIsNone(self.saida(p, 2))
        self.tocar(item, "allow")
        self.lista(0)
        self.assertEqual(self.d.alertas.mensagem()["estado"], "espera")

    def test_placa_desconectada_devolve_ao_mac(self):
        p = self.pedir()
        self.lista(1)
        self.placa.fechar()
        self.assertIsNone(self.saida(p, 2))
        self.assertIsNone(self.saida(self.pedir("outro"), 1))  # sem placa, nem espera

    def test_daemon_encerrado_devolve_ao_mac(self):
        p = self.pedir()
        self.lista(1)
        self.d.parar()
        self.assertIsNone(self.saida(p, 2))

    def test_recusado_no_mac_sai_da_lista(self):
        p = self.pedir()
        item, = self.lista(1)
        p.terminate()
        self.lista(0, 2)
        self.tocar(item, "allow")
        p.wait(2)
        self.assertEqual(p.stdout.read(), b"")

    def test_claude_fechado_sai_da_lista(self):
        for par in (os.pipe, socket.socketpair):  # o Claude pode usar qualquer um dos dois
            le, escreve = par()
            p = subprocess.Popen([sys.executable, "-I", "-S", os.path.join(self.pasta, "gancho.py")],
                                 stdin=subprocess.PIPE, stdout=escreve, env=dict(os.environ, CLAUDE_CODE_ENTRYPOINT="cli"))
            self.addCleanup(lambda p=p: (p.poll() is None and p.kill(), p.wait()))
            p.stdin.write(json.dumps({"hook_event_name": "PermissionRequest", "session_id": "s", "tool_name": "Bash",
                                      "tool_input": {"command": "ls"}}).encode())
            p.stdin.close()
            os.close(escreve) if isinstance(escreve, int) else escreve.close()
            self.lista(1)
            time.sleep(0.2)
            self.assertIsNone(p.poll())
            os.close(le) if isinstance(le, int) else le.close()
            self.assertEqual(p.wait(2), 0)
            self.lista(0, 2)

    def test_permitido_no_mac_sai_da_lista(self):
        p = self.pedir()
        self.lista(1)
        fim = self.gancho({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": "/x/proj",
                           "tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertIsNone(self.saida(fim))
        self.lista(0, 2)
        self.assertIsNone(self.saida(p))

    def test_comando_nao_vai_para_o_registro(self):
        p = self.pedir("echo segredo")
        self.tocar(self.lista(1)[0], "allow")
        self.assertEqual(self.saida(p), "allow")
        self.assertNotIn("segredo", " ".join(self.registro))


if __name__ == "__main__":
    unittest.main()
