import base64
import hashlib
import json
import os
import socket
import tempfile
import threading
import time
import unittest

import apps
import daemon
import icone
from test_daemon import USO, PlacaFalsa

AQUI = os.path.dirname(os.path.abspath(__file__))
BOM = 'import json, sys\nprint(json.dumps({"telas": [[{"t": "texto", "v": "ola " + "".join(sys.argv[1:])}]]}))\n'


def criar(raiz, pasta_app="teste", dados=BOM, **campos):
    pasta = os.path.join(raiz, pasta_app)
    os.makedirs(pasta)
    m = dict({"id": pasta_app, "nome": "Teste", "versao": "1.0", "resumo": "Um teste", "cor": "#1D4ED8"}, **campos)
    with open(os.path.join(pasta, "app.json"), "w") as f:
        json.dump(m, f)
    with open(os.path.join(pasta, "dados.py"), "w") as f:
        f.write(dados)
    with open(os.path.join(AQUI, "..", "icones", "relogio.png"), "rb") as origem:
        with open(os.path.join(pasta, "icone.png"), "wb") as f:
            f.write(origem.read())
    return pasta


class ComPasta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.raiz = tmp.name


class TesteFormato(ComPasta):
    def test_montar_cabe_em_uma_mensagem(self):
        m = apps.montar(criar(self.raiz, pasta_app="a" * 16, resumo="x" * 50))
        self.assertEqual(len(base64.b64decode(m["icone"])), icone.TAMANHO)
        self.assertLess(len(json.dumps(m)) + 20, daemon.LINHA_MAX)

    def test_manifesto_invalido(self):
        for n, campos in enumerate(({"id": "../x"}, {"id": "Nome"}, {"nome": "Comprido demais"}, {"versao": ""},
                                    {"cor": "azul"}, {"cor": "#FBBF24"}, {"intervalo": "5"})):
            with self.assertRaises(apps.Erro, msg=campos):
                apps.montar(criar(self.raiz, pasta_app="t%d" % n, **campos))

    def test_apps_da_biblioteca_sao_validos(self):
        for nome in ("mac", "clima"):
            self.assertEqual(apps.montar(apps.achar(nome))["app"], nome)

    def test_telas(self):
        telas = apps.validar_telas({"telas": [[{"t": "linha", "r": "Sensa\u00e7\u00e3o", "v": 5, "cor": "x"},
                                               {"t": "barra", "r": "b", "v": "1", "p": 900}]]})
        self.assertEqual(telas, [[{"t": "linha", "r": "Sensacao", "v": "5"}, {"t": "barra", "r": "b", "v": "1", "p": 100}]])
        for ruim in ({}, {"telas": []}, {"telas": [[{"t": "video"}]]}, {"telas": [[]] * 5}, {"telas": [["x"]]},
                     {"telas": [[{"t": "grafico", "v": [[1]]}]]}, {"telas": [[{"t": "numero", "v": 1}] * 6]},
                     {"telas": [[{"t": "texto", "v": "\\" * 24}] * 10] * 4}):
            with self.assertRaises(apps.Erro, msg=ruim):
                apps.validar_telas(ruim)

    def test_dados_com_defeito(self):
        for n, (codigo, motivo) in enumerate((("raise ValueError('quebrou')", "quebrou"), ("print('oi')", "JSON"),
                                              ("import time; time.sleep(30)", "demorou"))):
            with self.assertRaisesRegex(apps.Erro, motivo):
                apps.rodar_dados(criar(self.raiz, pasta_app="d%d" % n, dados=codigo), espera=0.5 if n == 2 else 10)

    def test_copia_preserva_a_config(self):
        origem, raiz = criar(self.raiz), os.path.join(self.raiz, "destino")
        for texto in ("padrao", "nova"):
            with open(os.path.join(origem, "config.json"), "w") as f:
                f.write(texto)
            apps.copiar(origem, raiz, "teste")
            if texto == "padrao":
                with open(os.path.join(raiz, "teste", "config.json"), "w") as f:
                    f.write("minha")
        with open(os.path.join(raiz, "teste", "config.json")) as f:
            self.assertEqual(f.read(), "minha")


class TesteDaemonApps(ComPasta):
    def setUp(self):
        super().setUp()
        self.registro, self.placa = [], PlacaFalsa()
        escuta = daemon.escutar(os.path.join(self.raiz, "daemon.sock"))
        self.apps = os.path.join(self.raiz, "apps")
        self.d = daemon.Daemon(lambda: USO, achar=lambda: self.placa.porta, intervalo=60, escuta=escuta,
                               registrar=self.registro.append, reiniciar=lambda fd: None, pasta_apps=self.apps)
        t = threading.Thread(target=self.d.rodar)
        t.start()

        def encerrar():
            self.d.parar()
            t.join(3)
            escuta.close()
            self.placa.fechar()
            self.assertFalse(t.is_alive())
        self.addCleanup(encerrar)
        self.placa.ler_tipo("uso")
        fim = time.monotonic() + 2
        while not self.d.placa_ok and time.monotonic() < fim:
            time.sleep(0.01)

    def pedir(self, mensagem):
        """Roda o cliente em outra thread. A lista devolvida vai recebendo as respostas."""
        respostas = []
        t = threading.Thread(target=lambda: respostas.extend(apps.pedir(mensagem, self.raiz, 10)))
        t.start()
        self.addCleanup(t.join, 5)
        return t, respostas

    def ler_sem_ok(self, tipo):
        while True:
            msg = self.placa.ler(3)
            self.assertIsNotNone(msg, "nao chegou %r" % tipo)
            if msg["tipo"] == tipo:
                return msg
            self.placa.enviar({"tipo": "ok", "id": msg["id"]})

    def test_instalar_recebe_a_resposta_da_placa(self):
        for erro in (None, "espaco"):
            t, r = self.pedir({"comando": "app", "corpo": {"tipo": "instalar", "app": "x"}})
            msg = self.ler_sem_ok("instalar")
            self.placa.enviar(dict({"tipo": "ok", "id": msg["id"]}, **({"erro": erro} if erro else {})))
            t.join(3)
            self.assertEqual([x.get("erro") for x in r], [erro])

    def test_pedidos_que_nao_sao_de_apps_sao_recusados(self):
        for corpo in ({"tipo": "wifi"}, {"tipo": "permissao"}, "x"):
            t, r = self.pedir({"comando": "app", "corpo": corpo})
            t.join(3)
            self.assertEqual(r, [{"erro": "comando desconhecido"}])

    def test_app_aberto_recebe_dados_e_acao(self):
        criar(self.apps)
        self.placa.enviar({"tipo": "aberto", "app": "teste"})
        msg = self.placa.ler_tipo("painel")
        self.assertEqual((msg["app"], msg["telas"]), ("teste", [[{"t": "texto", "v": "ola "}]]))
        for _ in range(2):  # a mesma acao repetida so vale uma vez
            self.placa.enviar({"tipo": "acao", "app": "teste", "acao": "ja", "n": 7})
        self.assertEqual(self.placa.ler_tipo("painel")["telas"][0][0]["v"], "ola ja")
        with self.assertRaises(AssertionError):
            self.placa.ler_tipo("painel", 0.8)

    def test_app_travado_nao_atrasa_avisos(self):
        criar(self.apps, dados="import time; time.sleep(4)")
        self.placa.enviar({"tipo": "aberto", "app": "teste"})
        time.sleep(0.5)
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(s.close)
        s.connect(os.path.join(self.raiz, "daemon.sock"))
        inicio = time.monotonic()
        s.sendall(b'{"evento":"Stop","sessao":"s","cwd":"/x/p"}\n')
        self.assertEqual(self.placa.ler_tipo("alertas", 2)["total"], 1)
        self.assertLess(time.monotonic() - inicio, 1)

    def test_nome_de_app_nao_sai_da_pasta(self):
        self.placa.enviar({"tipo": "aberto", "app": "../../x"}, {"tipo": "toque", "x": 1, "y": 1, "ms": 1})
        with self.assertRaises(AssertionError):
            self.placa.ler_tipo("painel", 0.5)
        self.assertEqual(self.d.app, "")

    def firmware(self, tamanho=4000):
        dados = os.urandom(tamanho)
        caminho = os.path.join(self.raiz, "f.bin")
        with open(caminho, "wb") as f:
            f.write(dados)
        t, r = self.pedir({"comando": "firmware", "caminho": caminho, "versao": "2.0"})
        msg = self.ler_sem_ok("ota")
        self.assertEqual((msg["tam"], msg["sha"]), (tamanho, hashlib.sha256(dados).hexdigest()))
        self.placa.enviar({"tipo": "ok", "id": msg["id"], "particao": "app0"})
        return dados, t, r

    def receber_firmware(self):
        recebido = b""
        while True:
            msg = self.placa.ler(3)
            self.placa.enviar({"tipo": "ok", "id": msg["id"]})
            if msg["tipo"] == "ota_fim":
                return recebido
            if msg["tipo"] == "bloco":
                self.assertEqual(msg["pos"], len(recebido))
                self.assertLessEqual(len(json.dumps(msg, separators=(",", ":"))), daemon.LINHA_MAX)
                recebido += base64.b64decode(msg["b64"])

    def test_firmware_completo_e_volta_ao_anterior(self):
        for particao, esperado in (("app1", "pronto"), ("app0", "voltou")):
            dados, t, r = self.firmware()
            self.placa.enviar({"tipo": "ota", "aceita": True})
            self.assertEqual(self.receber_firmware(), dados)
            time.sleep(0.2)
            self.placa.enviar({"tipo": "estado", "sistema": "2.0", "particao": particao})
            t.join(3)
            self.assertIn(esperado, json.dumps(r[-1]))

    def test_firmware_sem_toque_nao_envia_nada(self):
        _, t, r = self.firmware()
        with self.assertRaises(AssertionError):
            self.placa.ler_tipo("bloco", 0.5)
        self.placa.enviar({"tipo": "ota", "aceita": False})
        t.join(3)
        self.assertEqual(r[-1], {"erro": "recusado na placa"})


if __name__ == "__main__":
    unittest.main()
