import json
import os
import queue
import socket
import ssl
import stat
import tempfile
import threading
import time
import unittest

import configurar_wifi
import daemon
import rede
from test_daemon import FRACA, USO, PlacaFalsa

CHAVE = "ab" * 32


class PlacaRede:
    """Lado da placa por Wi-Fi: confere o certificado, como o firmware faz."""

    def __init__(self, porta, cert, chave=CHAVE, nome=rede.NOME):
        contexto = ssl.create_default_context(cadata=cert)
        self.tls = contexto.wrap_socket(socket.create_connection(("127.0.0.1", porta), 3), server_hostname=nome)
        self.tls.settimeout(3)
        self.arquivo = self.tls.makefile("rb")
        self.enviar({"tipo": "ola", "chave": chave})

    def enviar(self, *mensagens):
        self.tls.sendall(b"".join(json.dumps(m).encode() + b"\n" for m in mensagens))

    def ler(self):
        while True:
            linha = self.arquivo.readline()
            if not linha:
                return None
            if linha.strip():
                return json.loads(linha)

    def ler_tipo(self, tipo):
        while True:
            msg = self.ler()
            if msg is None:
                raise AssertionError("conexao fechada antes de %r" % tipo)
            self.enviar({"tipo": "ok", "id": msg["id"]})
            if msg["tipo"] == tipo:
                return msg

    def fechar(self):
        self.arquivo.close()
        self.tls.close()


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta, self.registro = os.path.join(tmp.name, "wifi"), []
        self.cert = rede.criar_certificado(self.pasta)

    def escutar(self, chegou):
        e = rede.Escuta(self.pasta, CHAVE, chegou, self.registro.append, porta=0, endereco="127.0.0.1")
        self.addCleanup(e.fechar)
        return e.porta

    def placa_rede(self, porta, **k):
        p = PlacaRede(porta, self.cert, **k)
        self.addCleanup(p.fechar)
        return p

    def esperar(self, condicao, limite=4.0):
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            if condicao():
                return
            time.sleep(0.01)
        self.fail("nao aconteceu; registro: %r" % self.registro)


class TesteEscuta(Base):
    def test_arquivos_so_do_dono(self):
        rede.salvar_chave(self.pasta, CHAVE)
        self.assertEqual(stat.S_IMODE(os.stat(self.pasta).st_mode), 0o700)
        for nome in ("key.pem", "chave"):
            self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.pasta, nome)).st_mode), 0o600)
        self.assertEqual(rede.ler_chave(self.pasta), CHAVE)
        self.assertEqual(rede.criar_certificado(self.pasta), self.cert)
        rede.esquecer(self.pasta)
        self.assertIsNone(rede.ler_chave(self.pasta))

    def test_chave_certa_entra(self):
        fila = queue.Queue()
        self.placa_rede(self.escutar(fila.put))
        fila.get(timeout=3).fechar()

    def test_chave_errada_e_lixo_sao_recusados(self):
        fila = queue.Queue()
        porta = self.escutar(fila.put)
        self.assertIsNone(self.placa_rede(porta, chave="cd" * 32).ler())
        with socket.create_connection(("127.0.0.1", porta), 3) as s:
            s.sendall(b"GET / HTTP/1.0\r\n\r\n")
            self.esperar(lambda: len(self.registro) == 2)
        self.placa_rede(porta)
        fila.get(timeout=3).fechar()
        self.assertTrue(fila.empty())
        self.assertNotIn("cdcd", "".join(self.registro))

    def test_conexao_parada_nao_segura_as_outras(self):
        prazo, rede.PRAZO_ENTRADA = rede.PRAZO_ENTRADA, 0.3
        self.addCleanup(setattr, rede, "PRAZO_ENTRADA", prazo)
        fila = queue.Queue()
        porta = self.escutar(fila.put)
        with socket.create_connection(("127.0.0.1", porta), 3):
            self.placa_rede(porta)
            fila.get(timeout=3).fechar()

    def test_placa_recusa_outro_certificado(self):
        porta = self.escutar(lambda c: c.fechar())
        outro = rede.criar_certificado(self.pasta + "2")
        with self.assertRaises(ssl.SSLError):
            PlacaRede(porta, outro)


class TesteDaemonRede(Base):
    def setUp(self):
        super().setUp()
        self.usb = None  # PlacaFalsa ligada no cabo
        for nome, valor in (("RECONECTAR", 0.1), ("ESPERA_OK", 0.15)):
            self.addCleanup(setattr, daemon, nome, getattr(daemon, nome))
            setattr(daemon, nome, valor)
        self.d = daemon.Daemon(lambda: USO, achar=lambda: self.usb and self.usb.porta, intervalo=60,
                               registrar=self.registro.append, reiniciar=lambda fd: None)
        self.porta = self.escutar(self.d.chegou)
        t = threading.Thread(target=self.d.rodar)
        t.start()

        def encerrar():
            self.d.parar()
            t.join(3)
            self.assertFalse(t.is_alive())
        self.addCleanup(encerrar)

    def ligar_cabo(self):
        usb = PlacaFalsa()
        self.addCleanup(usb.fechar)
        self.usb = usb
        return usb

    def test_uso_e_toques_por_wifi(self):
        p = self.placa_rede(self.porta)
        self.assertEqual(p.ler_tipo("uso")["dados"], USO["dados"])
        self.esperar(lambda: "placa conectada por Wi-Fi" in self.registro)
        p.enviar({"tipo": "toque", "x": 1, "y": 2, "ms": 3})
        self.esperar(lambda: "toque x=1 y=2 ms=3" in self.registro)

    def test_aviso_do_mac_por_wifi_e_na_reconexao(self):
        p = self.placa_rede(self.porta)
        p.ler_tipo("uso")
        self.d.leituras.put(FRACA)  # como faz a thread que le o Mac
        self.d._acordar()
        self.assertEqual(p.ler_tipo("aviso")["titulo"], "Bateria fraca")
        p.fechar()
        self.esperar(lambda: self.d.rede is None)
        p = self.placa_rede(self.porta)
        self.assertEqual(p.ler_tipo("aviso")["n"], 1)
        p.enviar({"tipo": "dispensar_aviso", "n": 1})
        self.assertEqual(p.ler_tipo("aviso")["n"], 0)

    def test_pedido_por_wifi_vira_so_um_aviso(self):
        p = self.placa_rede(self.porta)
        p.ler_tipo("uso")
        self.esperar(lambda: self.d.placa_ok and not self.d.esperando)
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        esperou = self.d._evento(json.dumps({
            "evento": "PermissionRequest", "sessao": "s", "cwd": "/x/proj", "ferramenta": "Bash", "pedido": "1",
            "espera": True, "entrada": {"command": "segredo"}}).encode(), a)
        self.assertFalse(esperou)
        self.assertEqual(self.d.permissoes.fila, [])
        msg = p.ler_tipo("alertas")
        self.assertEqual((msg["total"], msg["estado"]), (1, "espera"))
        self.assertNotIn("segredo", json.dumps(msg))

    def test_decisao_por_wifi_e_ignorada(self):
        p = self.placa_rede(self.porta)
        p.ler_tipo("uso")
        decidir, chamadas = self.d._decidir, []
        self.d._decidir = chamadas.append
        self.addCleanup(setattr, self.d, "_decidir", decidir)
        p.enviar({"tipo": "decisao", "r": "ab", "d": "allow"}, {"tipo": "toque", "x": 9, "y": 9, "ms": 9})
        self.esperar(lambda: "toque x=9 y=9 ms=9" in self.registro)
        self.assertEqual(chamadas, [])

    def test_reconecta_depois_de_cair(self):
        p = self.placa_rede(self.porta)
        p.ler_tipo("uso")
        p.tls.shutdown(socket.SHUT_RDWR)
        self.esperar(lambda: any("aguardando placa" in r and "conexao" in r for r in self.registro))
        self.placa_rede(self.porta).ler_tipo("uso")

    def test_wifi_sem_resposta_e_desligado(self):
        self.addCleanup(setattr, daemon, "ESPERA_OK_REDE", daemon.ESPERA_OK_REDE)
        daemon.ESPERA_OK_REDE = 0.2
        p = self.placa_rede(self.porta)
        while p.ler() is not None:
            pass
        self.esperar(lambda: any("sem resposta por Wi-Fi" in r for r in self.registro))

    def test_cabo_toma_o_lugar_do_wifi(self):
        p = self.placa_rede(self.porta)
        p.ler_tipo("uso")
        usb = self.ligar_cabo()
        usb.ler_tipo("uso")
        self.esperar(lambda: "placa conectada" in self.registro)
        while p.ler() is not None:
            pass
        self.assertIsNone(self.placa_rede(self.porta).ler())  # com o cabo funcionando, o Wi-Fi nao entra
        self.assertIsNone(self.d.rede)

    def test_outro_aparelho_no_usb_nao_impede_o_wifi(self):
        self.ligar_cabo()  # nunca responde
        self.esperar(lambda: self.d.falhas >= daemon.FALHAS_USB)
        p = self.placa_rede(self.porta)
        p.ler_tipo("uso")
        time.sleep(0.4)
        p.enviar({"tipo": "toque", "x": 4, "y": 5, "ms": 6})
        self.esperar(lambda: "toque x=4 y=5 ms=6" in self.registro)


class TesteConfigurar(Base):
    def test_mensagem_cabe_no_pior_caso(self):
        linha = configurar_wifi.montar("\u00e9" * 16, "\\" * 63, "m" * 63, "255.255.255.255", rede.nova_chave(), self.cert)
        self.assertLessEqual(len(linha), daemon.LINHA_MAX)
        self.assertEqual(json.loads(linha)["cert"], self.cert)

    def test_validar(self):
        configurar_wifi.validar("casa", "12345678")
        configurar_wifi.validar("aberta", "")
        for ssid, senha in (("", "12345678"), ("x" * 33, ""), ("casa", "curta"), ("casa", "x" * 64)):
            with self.assertRaises(configurar_wifi.Erro):
                configurar_wifi.validar(ssid, senha)

    def test_grava_e_reenvia_ate_confirmar(self):
        falsa = PlacaFalsa()
        self.addCleanup(falsa.fechar)
        placa = configurar_wifi.Placa(falsa.porta)
        self.addCleanup(placa.fechar)

        def responder():
            falsa.ler()  # a primeira se perde, como quando a placa reinicia
            falsa.enviar({"tipo": "ok", "id": falsa.ler()["id"]})
        t = threading.Thread(target=responder)
        t.start()
        placa.gravar(b'{"tipo":"wifi","id":1,"ssid":""}', espera=0.3)
        t.join(3)


if __name__ == "__main__":
    unittest.main()
