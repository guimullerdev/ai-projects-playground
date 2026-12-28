import json
import os
import select
import tempfile
import threading
import time
import tty
import unittest

import daemon

USO = {"hora": "10:00", "dados": {"hoje": {}}}
MAC = {"bateria": 80, "tomada": True, "disco": 50, "carga": 1.0, "nucleos": 8}
FRACA = dict(MAC, bateria=18, tomada=False)


class PlacaFalsa:
    """Lado da placa em um pseudo-terminal."""

    def __init__(self):
        self.fd, escravo = os.openpty()
        tty.setraw(escravo)  # sem eco, como uma serial de verdade
        self.porta = os.ttyname(escravo)
        self.escravo = escravo  # aberto, para o pty nao fechar entre conexoes
        self.resto = b""

    def ler(self, limite=3.0):
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            linha, sep, resto = self.resto.partition(b"\n")
            if sep:
                self.resto = resto
                if linha.strip():
                    return json.loads(linha)
            elif select.select([self.fd], [], [], 0.05)[0]:
                self.resto += os.read(self.fd, 4096)
        return None

    def ler_tipo(self, tipo, limite=3.0):
        """Confirma as mensagens, como a placa faz, ate chegar uma do tipo pedido."""
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            msg = self.ler(0.2)
            if msg:
                self.enviar({"tipo": "ok", "id": msg["id"]})
                if msg["tipo"] == tipo:
                    return msg
        raise AssertionError("nenhuma mensagem %r" % tipo)

    def enviar(self, *mensagens):
        for m in mensagens:
            os.write(self.fd, m if isinstance(m, bytes) else json.dumps(m).encode() + b"\r\n")

    def fechar(self):
        for fd in (self.fd, self.escravo):
            os.close(fd)


class TesteLinhas(unittest.TestCase):
    def test_linha_partida(self):
        l = daemon.Linhas()
        self.assertEqual(l.receber(b'{"tipo":"to'), [])
        self.assertEqual(l.receber(b'que"}\r\n{"tipo":"ok"}\n'), [{"tipo": "toque"}, {"tipo": "ok"}])

    def test_lixo_e_ignorado(self):
        l = daemon.Linhas()
        self.assertEqual(l.receber(b'\xff\xfe\nets Jul 29\n[1]\n{"x":1}\n{"tipo":5}\n{"tipo":"ok"}\n'),
                         [{"tipo": "ok"}])

    def test_linha_longa_em_pedacos_e_descartada_inteira(self):
        l = daemon.Linhas()
        self.assertEqual(l.receber(b"a" * 5000), [])
        self.assertEqual(l.receber(b'{"tipo":"ok"}\n{"tipo":"toque"}\n'), [{"tipo": "toque"}])


class TesteDaemon(unittest.TestCase):
    def setUp(self):
        self.registro = []
        self.placa = PlacaFalsa()
        self.porta = self.placa.porta
        reconectar, daemon.RECONECTAR = daemon.RECONECTAR, 0.1
        self.addCleanup(setattr, daemon, "RECONECTAR", reconectar)

    def iniciar(self, coletar=lambda: USO, intervalo=60, ler_mac=None):
        self.d = daemon.Daemon(coletar, achar=lambda: self.porta, intervalo=intervalo,
                               registrar=self.registro.append,
                               reiniciar=lambda fd: None, ler_mac=ler_mac, intervalo_mac=0.02)
        t = threading.Thread(target=self.d.rodar)
        t.start()

        def encerrar():
            self.d.parar()
            t.join(3)
            self.placa.fechar()
            self.assertFalse(t.is_alive())
        self.addCleanup(encerrar)

    def esperar(self, texto, limite=3.0):
        fim = time.monotonic() + limite
        while time.monotonic() < fim:
            if any(texto in r for r in self.registro):
                return
            time.sleep(0.01)
        self.fail("%r nao apareceu em %r" % (texto, self.registro))

    def test_envia_uso_e_recebe_confirmacao(self):
        self.iniciar()
        msg = self.placa.ler_tipo("uso")
        self.assertEqual((msg["tipo"], msg["hora"], msg["dados"]), ("uso", "10:00", USO["dados"]))
        self.esperar("placa conectada")

    def test_ok_de_outro_id_nao_confirma(self):
        self.iniciar()
        msg = self.placa.ler()
        self.placa.enviar({"tipo": "ok", "id": msg["id"] + 1}, {"tipo": "toque", "x": 1, "y": 1})
        self.esperar("toque")
        self.assertNotIn("placa conectada", self.registro)

    def test_toque_chega_durante_coleta_lenta(self):
        self.iniciar(coletar=lambda: time.sleep(1.5) or USO)
        time.sleep(0.2)
        inicio = time.monotonic()
        self.placa.enviar({"tipo": "toque", "x": 5, "y": 6, "ms": 7})
        self.esperar("toque x=5 y=6 ms=7", 0.5)
        self.assertLess(time.monotonic() - inicio, 0.5)

    def test_toques_durante_envio_de_uso_nao_se_perdem(self):
        self.iniciar(intervalo=0.005)
        for n in range(50):
            self.placa.enviar({"tipo": "toque", "x": n, "y": 0, "ms": n})
            self.placa.ler_tipo("uso")
        self.esperar("toque x=49")
        self.assertEqual(sum("toque" in r for r in self.registro), 50)

    def test_reenvia_quando_a_placa_reinicia(self):
        self.iniciar()
        primeiro = self.placa.ler_tipo("uso")
        self.placa.enviar(b"ets Jul 29 2019\r\n\r\n", {"tipo": "pronto"})
        self.assertGreater(self.placa.ler_tipo("alertas")["id"], primeiro["id"])
        self.placa.ler_tipo("uso")

    def test_reconecta_em_outra_porta(self):
        self.iniciar()
        self.placa.ler()
        antiga, self.placa = self.placa, PlacaFalsa()
        self.porta = self.placa.porta
        antiga.fechar()
        self.placa.ler_tipo("uso")
        self.esperar("aguardando placa")

    def test_placa_muda_e_reiniciada_no_maximo_tres_vezes(self):
        espera, daemon.ESPERA_OK = daemon.ESPERA_OK, 0.03
        self.addCleanup(setattr, daemon, "ESPERA_OK", espera)
        self.iniciar()
        self.esperar("placa nao respondeu")
        time.sleep(0.8)
        self.assertEqual(self.registro.count("reiniciando a placa"), 3)
        self.placa.enviar({"tipo": "toque", "x": 1, "y": 2})
        self.esperar("toque x=1 y=2")

    def test_erro_na_coleta_nao_derruba(self):
        self.iniciar(coletar=lambda: 1 / 0)
        self.esperar("erro ao somar")
        self.placa.enviar({"tipo": "toque", "x": 1, "y": 2})
        self.esperar("toque x=1 y=2")

    def silencio(self):
        """Confirma o que ainda houver e devolve os tipos recebidos."""
        tipos = []
        while True:
            msg = self.placa.ler(0.3)
            if not msg:
                return tipos
            self.placa.enviar({"tipo": "ok", "id": msg["id"]})
            tipos.append(msg["tipo"])

    def aviso(self):
        msg = self.placa.ler_tipo("aviso")
        del msg["id"]
        return msg

    def test_aviso_do_mac_chega_so_quando_muda(self):
        leitura = dict(MAC)
        self.iniciar(ler_mac=lambda: leitura)
        self.assertEqual(self.aviso(), {"tipo": "aviso", "n": 0})
        self.silencio()
        leitura.update(FRACA)
        self.assertEqual(self.aviso(), {"tipo": "aviso", "n": 1, "titulo": "Bateria fraca",
                                        "texto": "18%, fora da tomada", "nivel": "atencao", "app": "mac"})
        self.esperar("aviso do Mac: Bateria fraca (18%, fora da tomada)")
        self.assertNotIn("aviso", self.silencio())
        leitura.update(MAC)
        self.assertEqual(self.aviso()["n"], 0)
        self.esperar("aviso do Mac: nenhum")

    def test_dispensar_aviso(self):
        self.iniciar(ler_mac=lambda: dict(FRACA, disco=95))
        self.esperar("aviso do Mac: Bateria fraca")
        self.silencio()
        for n in (True, "1", 1.0, None):
            self.placa.enviar({"tipo": "dispensar_aviso", "n": n})
        self.assertEqual(self.silencio(), [])
        self.placa.enviar({"tipo": "dispensar_aviso", "n": 1})
        self.assertEqual(self.aviso()["n"], 2)
        self.placa.enviar({"tipo": "dispensar_aviso", "n": 1})  # toque atrasado
        self.assertEqual(self.silencio(), [])
        self.placa.enviar({"tipo": "dispensar_aviso", "n": 2})
        self.assertEqual(self.aviso(), {"tipo": "aviso", "n": 0})

    def test_ordem_e_reenvio_do_aviso(self):
        self.iniciar(ler_mac=lambda: FRACA)
        self.esperar("aviso do Mac")
        self.placa.ler_tipo("uso")
        self.silencio()
        self.placa.enviar({"tipo": "pronto"})
        self.assertEqual(self.silencio(), ["pedidos", "alertas", "aviso", "atividade", "uso"])

    def test_firmware_antigo_recusa_o_aviso_e_a_fila_segue(self):
        self.iniciar()
        msg = self.placa.ler(3)
        while msg["tipo"] != "aviso":
            self.placa.enviar({"tipo": "ok", "id": msg["id"]})
            msg = self.placa.ler(3)
        self.placa.enviar({"tipo": "ok", "id": msg["id"], "erro": "tipo"})
        self.placa.ler_tipo("uso")

    def test_erro_na_leitura_do_mac_nao_derruba(self):
        self.iniciar(ler_mac=lambda: 1 / 0)
        self.esperar("erro ao ler o Mac")
        self.placa.ler_tipo("uso")

    def test_leitura_estranha_nao_derruba(self):
        self.iniciar(ler_mac=lambda: None)
        self.esperar("erro ao vigiar o Mac")
        self.placa.ler_tipo("uso")


class TesteTrava(unittest.TestCase):
    def test_so_um_daemon(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "sub", "daemon.lock")
            primeira = daemon.travar(caminho)
            self.assertIsNotNone(primeira)
            self.assertIsNone(daemon.travar(caminho))
            primeira.close()
            segunda = daemon.travar(caminho)
            self.assertIsNotNone(segunda)
            segunda.close()


if __name__ == "__main__":
    unittest.main()
