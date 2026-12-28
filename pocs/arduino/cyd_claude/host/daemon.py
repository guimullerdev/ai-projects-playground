#!/usr/bin/env python3
"""Unico dono da serial do CYD: envia o uso e os alertas do Claude Code e recebe os toques.

Sem o cabo, a placa pode chegar por Wi-Fi (veja configurar_wifi.py). As aprovacoes so valem pelo cabo.

Uso: python3 daemon.py [--porta /dev/cu.usbserial-110] [--intervalo 15]
"""
import argparse
import base64
import collections
import fcntl
import glob
import hashlib
import json
import os
import queue
import select
import signal
import socket
import struct
import sys
import termios
import threading
import time
from datetime import datetime

import apps
import medidor
import rede
import vigias
from alertas import Alertas
from atividade import Atividade
from permissao import Permissoes
from vigias import Vigias

PASTA = os.path.expanduser("~/Library/Application Support/cyd-claude")
LINHA_MAX = 2048
ESPERA_OK = 3.0
ESPERA_OK_REDE = 8.0
RECONECTAR = 2.0
ESPERA_GANCHO = 1.0
GANCHO_MAX = 16384
MAX_REINICIOS = 3  # por conexao, para nao insistir com um aparelho que nao e a placa
FALHAS_USB = 3  # sem resposta no cabo depois disso, a placa pode entrar por Wi-Fi
PASTA_WIFI = os.path.join(PASTA, "wifi")
PASTA_APPS = os.path.join(PASTA, "apps")
APP_FECHADO = 45.0  # a placa avisa a cada 15 s qual app esta aberto
BLOCO = 1344  # bytes de firmware por mensagem; em base64 cabem em LINHA_MAX
PRAZO_TOQUE, PRAZO_BLOCO, PRAZO_REINICIO = 130.0, 90.0, 240.0
POR_REDE = ("toque", "dispensar", "dispensar_aviso", "aberto", "acao", "ota", "estado")  # o que a placa pode mandar por Wi-Fi


def achar_porta():
    portas = sorted(glob.glob("/dev/cu.usbserial-*") + glob.glob("/dev/cu.wchusbserial*"))
    return portas[0] if portas else None


def abrir(porta):
    fd = os.open(porta, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    try:
        a = termios.tcgetattr(fd)
        a[0] = a[1] = a[3] = 0
        a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        a[4] = a[5] = termios.B115200
        a[6][termios.VMIN], a[6][termios.VTIME] = 1, 0
        termios.tcsetattr(fd, termios.TCSANOW, a)
    except termios.error as erro:
        os.close(fd)
        raise OSError(str(erro))
    return fd


def reiniciar(fd):
    """Reinicia o ESP32: RTS segura o pino EN, e DTR solto evita o modo de gravacao."""
    def linha(operacao, qual):
        fcntl.ioctl(fd, operacao, struct.pack("i", qual))
    linha(termios.TIOCMBIC, termios.TIOCM_DTR)
    linha(termios.TIOCMBIS, termios.TIOCM_RTS)
    time.sleep(0.15)
    linha(termios.TIOCMBIC, termios.TIOCM_RTS)


def travar(caminho):
    """Impede dois daemons ao mesmo tempo. Retorna None se ja houver outro."""
    os.makedirs(os.path.dirname(caminho), mode=0o700, exist_ok=True)
    arquivo = open(caminho, "w")
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arquivo.close()
        return None
    return arquivo


def escutar(caminho):
    """Socket por onde os ganchos avisam o daemon; so o dono da conta pode usar.

    Chamar com a trava em maos: um socket antigo no caminho e apagado.
    """
    os.chmod(os.path.dirname(caminho), 0o700)
    if os.path.exists(caminho):
        os.unlink(caminho)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    mascara = os.umask(0o177)
    try:
        s.bind(caminho)
    finally:
        os.umask(mascara)
    s.listen(16)
    s.setblocking(False)
    return s


class Linhas:
    """Junta pedacos da serial em mensagens e ignora o que nao for uma mensagem."""

    def __init__(self):
        self.resto = b""
        self.descartar = False

    def receber(self, pedaco):
        *completas, self.resto = (self.resto + pedaco).split(b"\n")
        mensagens = []
        for linha in completas:
            if not self.descartar and len(linha) <= LINHA_MAX:
                try:
                    msg = json.loads(linha.decode("utf-8"))
                except ValueError:
                    msg = None
                if isinstance(msg, dict) and isinstance(msg.get("tipo"), str):
                    mensagens.append(msg)
            self.descartar = False
        if len(self.resto) > LINHA_MAX:
            self.resto, self.descartar = b"", True
        return mensagens


def registrar(texto):
    print(datetime.now().strftime("%H:%M:%S.%f")[:-3], texto, flush=True)


class Daemon:
    def __init__(self, coletar, achar=achar_porta, intervalo=15.0, registrar=registrar,
                 reiniciar=reiniciar, escuta=None, pasta_apps=PASTA_APPS,
                 ler_mac=None, intervalo_mac=60.0):
        self.coletar, self.achar = coletar, achar
        self.intervalo, self.registrar = intervalo, registrar
        self.reiniciar = reiniciar
        self.escuta = escuta
        self.clientes = {}  # conexao do gancho -> (bytes recebidos, prazo)
        self.alertas = Alertas()
        self.permissoes = Permissoes()  # cada pedido guarda a conexao do gancho que espera
        self.atividade, self.trabalhando = Atividade(), 0
        self.placa_ok = False  # a placa confirmou o ultimo envio
        self.falhas = 0  # envios seguidos sem confirmacao nesta conexao
        self.parado = threading.Event()
        self.coletas = queue.Queue()
        self.ler_mac, self.intervalo_mac = ler_mac, intervalo_mac
        self.leituras = queue.Queue()
        self.vigias = Vigias()
        self.acorda_r, self.acorda_w = os.pipe()
        for fd in (self.acorda_r, self.acorda_w):
            os.set_blocking(fd, False)
        self.fd = self.porta = self.uso = self.estado = None
        self.rede = None  # rede.Conexao em uso; entao self.fd e o descritor dela
        self.chegadas = queue.Queue()  # conexoes por Wi-Fi ja identificadas
        self.ignorada = None  # porta USB que nao respondeu, ate ser desconectada
        self.linhas, self.saida = Linhas(), b""
        self.proximo_id = 0
        self.pendentes = set()  # o que a placa ainda precisa receber: "alertas", "pedidos", "aviso", "atividade" e "uso"
        self.esperando = None  # (id, prazo, tipo) da ultima mensagem sem confirmacao
        self.reconectar_em = 0.0
        self.pasta_apps = pasta_apps
        self.comandos = collections.deque()  # (mensagem, conexao de quem pediu), um por vez
        self.app, self.app_visto, self.app_proximo = "", 0.0, 0.0  # app instalado que esta aberto na placa
        self.app_acao, self.acao_vista = "", None
        self.app_rodando, self.painel = False, None
        self.paineis = queue.Queue()
        self.firmware = None

    # A leitura dos registros roda em outra thread, para nao atrasar os toques.
    def _coletor(self):
        while not self.parado.is_set():
            try:
                self.coletas.put(self.coletar())
                self._acordar()
            except Exception as erro:  # um registro estranho nao pode derrubar o daemon
                self.registrar("erro ao somar o uso: %r" % erro)
            self.parado.wait(self.intervalo)

    # O pmset pode demorar: tambem em outra thread. A decisao fica na principal.
    def _leitor_mac(self):
        while not self.parado.is_set():
            try:
                self.leituras.put(self.ler_mac())
                self._acordar()
            except Exception as erro:
                self.registrar("erro ao ler o Mac: %r" % erro)
            self.parado.wait(self.intervalo_mac)

    def _avisar(self):
        aviso = self.vigias.mensagem()
        resumo = "%s (%s)" % (aviso["titulo"], aviso["texto"]) if aviso["n"] else "nenhum"
        self.registrar("aviso do Mac: " + resumo)
        self._agendar("aviso")

    def _acordar(self):
        try:
            os.write(self.acorda_w, b"x")
        except BlockingIOError:
            pass  # ja ha um aviso pendente

    def chegou(self, conexao):
        """Recebe uma placa por Wi-Fi. Chamado de outra thread."""
        self.chegadas.put(conexao)
        self._acordar()

    def parar(self):
        self.parado.set()
        self._acordar()

    def rodar(self):
        coletor = threading.Thread(target=self._coletor, daemon=True)
        coletor.start()
        if self.ler_mac:
            threading.Thread(target=self._leitor_mac, daemon=True).start()
        try:
            while not self.parado.is_set():
                self._passo()
        finally:
            self.parado.set()
            if self.fd is not None:
                self._fechar()
            while not self.chegadas.empty():
                self.chegadas.get().fechar()
            for conexao in self.clientes:
                conexao.close()
            self._liberar(lambda p: True)
            self._falhar_comandos("daemon encerrado")
            self._fim_firmware(erro="daemon encerrado")

    def _mudar_estado(self, novo):
        if novo != self.estado:
            self.estado = novo
            self.registrar(novo)

    def _passo(self):
        if (self.fd is None or self.rede) and time.monotonic() >= self.reconectar_em:
            self._conectar()
        serial = [] if self.fd is None else [self.fd]
        ganchos = [self.escuta] + list(self.clientes) if self.escuta else []
        ganchos += [p["canal"] for p in self.permissoes.fila]
        espera = 0.5
        if self.esperando:
            espera = min(espera, max(0.0, self.esperando[1] - time.monotonic()))
        prontos, livres, _ = select.select([self.acorda_r] + serial + ganchos,
                                           serial if self.saida else [], [], espera)
        self._ver_permissoes(prontos)
        self._ler_ganchos(prontos)
        self._ver_atividade()
        self._ver_app()
        self._ver_firmware()
        if self.acorda_r in prontos:
            os.read(self.acorda_r, 1024)
            while not self.coletas.empty():
                self.uso = self.coletas.get()
                self._agendar("uso")
            while not self.leituras.empty():
                try:
                    if self.vigias.atualizar(self.leituras.get()):
                        self._avisar()
                except Exception as erro:  # uma leitura estranha nao pode derrubar o daemon
                    self.registrar("erro ao vigiar o Mac: %r" % erro)
            while not self.chegadas.empty():
                self._entrar_rede(self.chegadas.get())
        if self.fd is None:
            return
        try:
            if self.rede:
                for msg in self.linhas.receber(self.rede.ler()):
                    self._tratar(msg)
                if self.saida:
                    self.saida = self.saida[self.rede.escrever(self.saida):]
            elif self.fd in prontos:
                pedaco = os.read(self.fd, 4096)
                if not pedaco:
                    raise OSError("porta desconectada")
                for msg in self.linhas.receber(pedaco):
                    self._tratar(msg)
            if not self.rede and self.fd in livres and self.saida:
                self.saida = self.saida[os.write(self.fd, self.saida):]
            if not self.rede and not os.path.exists(self.porta):
                raise OSError("porta desconectada")
        except BlockingIOError:
            pass
        except OSError as erro:
            self._desconectar(erro)
            return
        if self.esperando and time.monotonic() > self.esperando[1]:
            self._sem_resposta()

    def _ver_atividade(self):
        paradas = [p["sessao"] for p in self.permissoes.fila]
        paradas += [s for s, a in self.alertas.sessoes.items() if a["estado"] == "espera"]
        total = self.atividade.total(time.monotonic(), paradas)
        if total != self.trabalhando:
            self.trabalhando = total
            self._agendar("atividade")

    def _ler_ganchos(self, prontos):
        agora = time.monotonic()
        if self.escuta in prontos:
            try:
                conexao, _ = self.escuta.accept()
                conexao.setblocking(False)
                self.clientes[conexao] = (b"", agora + ESPERA_GANCHO)
            except OSError:
                pass  # o gancho desistiu antes de ser atendido
        for conexao, (dados, prazo) in list(self.clientes.items()):
            if conexao in prontos:
                try:
                    pedaco = conexao.recv(4096)
                except OSError:
                    pedaco = b""
                dados += pedaco
                self.clientes[conexao] = (dados, prazo)
                if pedaco and b"\n" not in dados and len(dados) <= GANCHO_MAX:
                    continue
                if self._evento(dados.partition(b"\n")[0], conexao):
                    del self.clientes[conexao]  # segue aberta, a espera da resposta
                    continue
            elif agora < prazo:
                continue
            conexao.close()
            del self.clientes[conexao]

    def _evento(self, linha, conexao):
        """Trata o aviso de um gancho. Retorna True se ele vai esperar uma resposta."""
        try:
            msg = json.loads(linha.decode("utf-8"))
        except ValueError:
            return False
        if isinstance(msg, dict) and "comando" in msg:
            return self._comando(msg, conexao)
        if not isinstance(msg, dict) or not isinstance(msg.get("sessao"), str):
            return False
        tipo, sessao, pedido = msg.get("evento"), msg["sessao"], None
        self.atividade.evento(msg, time.monotonic())
        if tipo == "PermissionRequest" and msg.get("espera") is True and self.placa_ok and not self.rede:
            pedido = self.permissoes.adicionar(msg, conexao, time.monotonic())
        # Quem esta na lista de pedidos nao precisa de alerta: ele cobriria a tela.
        na_lista = pedido or (tipo == "Notification" and any(p["sessao"] == sessao for p in self.permissoes.fila))
        mudou = not na_lista and self.alertas.evento(msg)
        if tipo in ("PostToolUse", "PostToolUseFailure"):  # permitido no Mac
            mudou |= self._liberar(lambda p: (p["sessao"], p["pedido"]) == (sessao, msg.get("pedido")))
        elif tipo in ("StopFailure", "UserPromptSubmit", "Interrupt", "SessionEnd") or (
                tipo == "Stop" and not msg.get("pausada")):
            mudou |= self._liberar(lambda p: p["sessao"] == sessao)
        if mudou or pedido:
            self._mostrar_tela()
        return pedido is not None

    # Pedidos do apps.py e do atualizar.py, pelo mesmo socket dos ganchos.

    def _responder(self, conexao, resposta):
        """Manda uma linha a quem pediu. Retorna False se ele ja saiu."""
        try:
            conexao.sendall(json.dumps(resposta).encode() + b"\n")
            return True
        except OSError:
            return False

    def _comando(self, msg, conexao):
        """Retorna True se a conexao fica aberta a espera da placa."""
        corpo, erro = msg.get("corpo"), None
        if not self.placa_ok:
            erro = "a placa nao esta conectada"
        elif msg["comando"] == "app" and isinstance(corpo, dict) and corpo.get("tipo") in ("instalar", "remover", "apps", "tela"):
            self.comandos.append((corpo, conexao))
            self._enviar()
            return True
        elif msg["comando"] == "firmware" and self.firmware:
            erro = "ja ha uma atualizacao em andamento"
        elif msg["comando"] == "firmware":
            try:
                with open(msg.get("caminho") or "", "rb") as arquivo:
                    dados = arquivo.read()
            except OSError as falha:
                erro = str(falha)
            else:
                self.firmware = {"dados": dados, "versao": str(msg.get("versao"))[:10], "pos": 0, "canal": conexao,
                                 "fase": "pedir", "prazo": time.monotonic() + PRAZO_BLOCO, "particao": None, "p": -1}
                self._enviar()
                return True
        else:
            erro = "comando desconhecido"
        self._responder(conexao, {"erro": erro})
        return False

    def _falhar_comandos(self, erro):
        while self.comandos:
            _, conexao = self.comandos.popleft()
            self._responder(conexao, {"erro": erro})
            conexao.close()

    # App instalado que esta aberto na placa: roda o dados.py dele em outra thread.

    def _ver_app(self):
        agora = time.monotonic()
        while not self.paineis.empty():
            app, painel = self.paineis.get()
            self.app_rodando = False
            if app == self.app:
                self.painel = dict(painel, tipo="painel", app=app, quando=datetime.now().strftime("%H:%M"))
                self._agendar("painel")
        if self.app and agora - self.app_visto > APP_FECHADO:
            self.app = ""
        if self.app and not self.app_rodando and (self.app_acao or agora >= self.app_proximo):
            app, acao, self.app_acao = self.app, self.app_acao, ""
            self.app_rodando = True
            self.app_proximo = agora + apps.intervalo(self.pasta_apps, app)
            threading.Thread(target=self._rodar_app, args=(app, acao), daemon=True).start()

    def _rodar_app(self, app, acao):
        try:
            painel = {"telas": apps.executar(self.pasta_apps, app, acao)}
        except apps.Erro as erro:
            painel = {"erro": medidor.ascii_puro(str(erro))[:60]}
            self.registrar("app %s: %s" % (app, erro))
        except Exception as erro:  # um app com defeito nao pode derrubar o daemon
            painel = {"erro": "erro no app"}
            self.registrar("app %s: %r" % (app, erro))
        self.paineis.put((app, painel))
        self._acordar()

    # Envio de firmware: pedir -> tocar -> enviar -> fechar -> reiniciar.

    def _fim_firmware(self, **resultado):
        f, self.firmware = self.firmware, None
        if f:
            self.registrar("firmware: %s" % (resultado.get("erro") or "atualizado"))
            self._responder(f["canal"], resultado)
            f["canal"].close()

    def _ver_firmware(self):
        f = self.firmware
        if f and time.monotonic() > f["prazo"]:
            self._fim_firmware(erro={"tocar": "ninguem confirmou na placa", "reiniciar": "a placa nao voltou"}.get(
                f["fase"], "a placa parou de responder"))

    def _fase_firmware(self, fase, prazo):
        self.firmware.update(fase=fase, prazo=time.monotonic() + prazo)
        self._responder(self.firmware["canal"], {"fase": fase})

    def _mensagem_firmware(self):
        f = self.firmware
        if f["fase"] == "pedir":
            return {"tipo": "ota", "tam": len(f["dados"]), "sha": hashlib.sha256(f["dados"]).hexdigest(),
                    "versao": f["versao"]}
        if f["fase"] == "enviar":
            pedaco = f["dados"][f["pos"]:f["pos"] + BLOCO]
            return {"tipo": "bloco", "pos": f["pos"], "b64": base64.b64encode(pedaco).decode("ascii")}
        return {"tipo": "ota_fim"} if f["fase"] == "fechar" else None

    def _ok_firmware(self, msg):
        f = self.firmware
        if not f:
            return
        if msg.get("erro"):
            self._fim_firmware(erro="a placa recusou: %s" % msg["erro"])
        elif f["fase"] == "pedir":
            f["particao"] = msg.get("particao")
            self._fase_firmware("tocar", PRAZO_TOQUE)
        elif f["fase"] == "enviar":
            f["pos"] = min(f["pos"] + BLOCO, len(f["dados"]))
            f["prazo"] = time.monotonic() + PRAZO_BLOCO
            p = f["pos"] * 100 // len(f["dados"])
            if p != f["p"]:
                f["p"] = p
                self._responder(f["canal"], {"p": p})
            if f["pos"] == len(f["dados"]):
                self._fase_firmware("fechar", PRAZO_BLOCO)
        elif f["fase"] == "fechar":
            self._fase_firmware("reiniciar", PRAZO_REINICIO)

    def _liberar(self, condicao):
        """Desiste de responder pela placa: o gancho sai sem decisao e vale a janela do Mac."""
        fora = self.permissoes.tirar(condicao)
        for p in fora:
            p["canal"].close()
        return bool(fora)

    def _devolver(self, condicao):
        """Libera pedidos que ninguem respondeu e avisa que eles esperam no Mac."""
        fora = [p for p in self.permissoes.fila if condicao(p)]
        self._liberar(condicao)
        for p in fora:
            self.alertas.evento({"evento": "PermissionRequest", "sessao": p["sessao"], "pedido": p["pedido"],
                                 "cwd": p["pasta"], "ferramenta": p["ferramenta"]})
        return bool(fora)

    def _ver_permissoes(self, prontos):
        agora = time.monotonic()
        # O Claude encerra o gancho quando o pedido e recusado no Mac.
        fechadas = self.permissoes.tirar(lambda p: p["canal"] in prontos)
        for p in fechadas:
            p["canal"].close()
        vencidas = self._devolver(lambda p: agora >= p["prazo"])
        if fechadas or vencidas:
            self._mostrar_tela()

    def _decidir(self, msg):
        p = self.permissoes.responder(msg.get("r"), msg.get("d"), time.monotonic())
        if p:
            decisao = msg["d"]
            try:
                if p["canal"].recv(1, socket.MSG_PEEK) == b"":
                    decisao = "respondido no Mac"
            except BlockingIOError:
                pass  # aberta e sem dados: o gancho segue esperando
            except OSError:
                decisao = "respondido no Mac"
            if decisao in ("allow", "deny"):
                try:
                    p["canal"].sendall(json.dumps({"decisao": decisao}).encode() + b"\n")
                except OSError:
                    decisao = "respondido no Mac"
            p["canal"].close()
            self.registrar("permissao: %s (%s)" % (decisao, p["ferramenta"]))
        self._mostrar_tela()  # tambem corrige a placa quando a resposta nao valeu

    def _mostrar_tela(self):
        a = self.alertas.mensagem()
        self.registrar("alertas: %d%s, pedidos: %d" % (
            a["total"], " (%s, %s)" % (a["estado"], a["projeto"]) if a["total"] else "", len(self.permissoes.fila)))
        self._agendar("alertas", "pedidos")

    def _sem_resposta(self):
        """Tenta de novo; a cada segunda falha seguida, reinicia a placa. Por Wi-Fi, ela que se conecte de novo."""
        if self.rede:
            self._desconectar("sem resposta por Wi-Fi")
            return
        self.falhas += 1
        self._perder_placa()
        self._mudar_estado("placa nao respondeu")
        self.pendentes.add(self.esperando[2])
        if self.falhas % 2 or self.falhas > 2 * MAX_REINICIOS:
            self.esperando, self.saida = None, b""
            self._enviar()
            return
        self.esperando, self.saida = None, b""
        self.registrar("reiniciando a placa")
        try:
            self.reiniciar(self.fd)  # ela responde com "pronto", que reenvia tudo
        except OSError as erro:
            self._desconectar(erro)
            return
        self.esperando = (None, time.monotonic() + ESPERA_OK, "uso")

    def _perder_placa(self):
        self.placa_ok = False
        self._falhar_comandos("a placa parou de responder")
        if self._devolver(lambda p: True):
            self.registrar("pedidos devolvidos ao Mac")
            self.pendentes |= {"alertas", "pedidos"}

    def _conectar(self):
        self.reconectar_em = time.monotonic() + RECONECTAR
        porta = self.achar()
        if porta != self.ignorada:
            self.ignorada = None
        if not porta or self.ignorada:
            if not self.rede:
                self._mudar_estado("aguardando placa")
            return
        try:
            fd = abrir(porta)
        except OSError as erro:
            if not self.rede:
                self._mudar_estado("aguardando placa: %s" % erro)
            return
        if self.rede:
            self._desconectar("trocando para o cabo")
        self.fd, self.porta = fd, porta
        self.linhas, self.falhas = Linhas(), 0
        self._enviar_tudo()

    def _entrar_rede(self, conexao):
        if self.fd is not None and not self.rede and self.falhas < FALHAS_USB:
            conexao.fechar()  # o cabo tem prioridade
            return
        if self.fd is not None:
            if not self.rede:
                self.ignorada = self.porta
            self._desconectar("trocando para o Wi-Fi")
        self.rede, self.fd = conexao, conexao.fileno()
        self.linhas, self.falhas = Linhas(), 0
        self._enviar_tudo()

    def _fechar(self):
        if self.rede:
            self.rede.fechar()
        else:
            os.close(self.fd)
        self.fd = self.rede = None

    def _desconectar(self, erro):
        self._fechar()
        self.saida, self.esperando = b"", None
        self._perder_placa()
        self.reconectar_em = time.monotonic() + RECONECTAR
        self._mudar_estado("aguardando placa: %s" % erro)

    def _agendar(self, *tipos):
        self.pendentes.update(tipos)
        self._enviar()

    def _enviar_tudo(self):
        self.esperando, self.saida = None, b""
        self.pendentes = {"alertas", "pedidos", "aviso", "atividade", "uso"}
        self.app_proximo = 0.0
        self._enviar()

    def _enviar(self):
        """Envia um item pendente por vez, com o conteudo atual; os pedidos primeiro."""
        if self.fd is None or self.esperando:
            return
        if "pedidos" in self.pendentes:
            tipo, corpo = "pedidos", self.permissoes.mensagem(os.path.expanduser("~"))
        elif "alertas" in self.pendentes:
            tipo, corpo = "alertas", dict(self.alertas.mensagem(), tipo="alertas")
        elif "aviso" in self.pendentes:
            tipo, corpo = "aviso", dict(self.vigias.mensagem(), tipo="aviso")
        elif "atividade" in self.pendentes:
            tipo, corpo = "atividade", {"tipo": "atividade", "trabalhando": self.trabalhando}
        elif "uso" in self.pendentes and self.uso is not None:
            fuso = datetime.now().astimezone().utcoffset()
            tipo, corpo = "uso", dict(self.uso, tipo="uso", agora=int(time.time()), fuso=int(fuso.total_seconds()))
        elif self.comandos:
            tipo, corpo = "comando", self.comandos[0][0]
        elif "painel" in self.pendentes and self.painel:
            tipo, corpo = "painel", self.painel
        elif self.firmware and self._mensagem_firmware():
            tipo, corpo = "firmware", self._mensagem_firmware()
        else:
            return
        self.pendentes.discard(tipo)
        self.proximo_id += 1
        # O \n inicial encerra qualquer linha que tenha ficado pela metade na placa.
        self.saida = b"\n" + json.dumps(dict(corpo, id=self.proximo_id),
                                        separators=(",", ":")).encode("ascii") + b"\n"
        self.esperando = (self.proximo_id, time.monotonic() + (ESPERA_OK_REDE if self.rede else ESPERA_OK), tipo)

    def _tratar(self, msg):
        tipo = msg["tipo"]
        if tipo == "ok":
            if self.esperando and msg.get("id") == self.esperando[0]:
                enviado = self.esperando[2]
                self.esperando, self.falhas, self.placa_ok = None, 0, True
                if enviado == "comando" and self.comandos:
                    _, conexao = self.comandos.popleft()
                    self._responder(conexao, msg)
                    conexao.close()
                elif enviado == "firmware":
                    self._ok_firmware(msg)
                self._mudar_estado("placa conectada por Wi-Fi" if self.rede else "placa conectada")
                self._enviar()
        elif self.rede and tipo not in POR_REDE:
            pass  # nada que aprove ou reinicie vale por Wi-Fi
        elif tipo == "pronto":
            self.registrar("placa iniciou, memoria em bytes: %s" % {
                k: msg.get(k) for k in ("sistema", "motivo", "ram_livre", "ram_total", "psram", "flash")})
            self._enviar_tudo()
        elif tipo == "toque":
            self.registrar("toque x=%s y=%s ms=%s" % (msg.get("x"), msg.get("y"), msg.get("ms")))
        elif tipo == "dispensar":
            if self.alertas.dispensar(msg.get("n")):
                self._mostrar_tela()
        elif tipo == "dispensar_aviso":
            n = msg.get("n")
            if type(n) is int and self.vigias.dispensar(n):  # True nao vale como 1
                self._avisar()
        elif tipo == "aberto":
            app = msg.get("app")
            app = app if apps.id_valido(app) else ""
            if app != self.app:
                self.app, self.app_proximo, self.painel = app, 0.0, None
            self.app_visto = time.monotonic()
        elif tipo == "acao":
            chave = (msg.get("app"), msg.get("n"))
            if msg.get("app") == self.app and self.app and chave != self.acao_vista:
                self.acao_vista = chave
                self.app_acao = str(msg.get("acao") or "")[:24]
        elif tipo == "ota":
            if self.firmware and self.firmware["fase"] == "tocar":
                if msg.get("aceita") is True:
                    self._fase_firmware("enviar", PRAZO_BLOCO)
                    self._enviar()
                else:
                    self._fim_firmware(erro="recusado na placa")
        elif tipo == "estado":
            f = self.firmware
            if f and f["fase"] == "reiniciar":
                if msg.get("particao") != f["particao"]:
                    self._fim_firmware(fase="pronto", sistema=msg.get("sistema"))
                else:
                    self._fim_firmware(erro="a placa voltou para o firmware anterior")
        elif tipo == "decisao":
            self._decidir(msg)
        elif tipo in ("abrir", "fechar"):
            self.permissoes.abrir(msg.get("r") if tipo == "abrir" else None)
            self._agendar("pedidos")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--porta", help="porta serial (padrao: detecta sozinho)")
    ap.add_argument("--intervalo", type=float, default=15, help="segundos entre envios do uso")
    args = ap.parse_args()
    trava = travar(os.path.join(PASTA, "daemon.lock"))
    if trava is None:
        sys.exit("Ja existe um daemon rodando.")
    caminho = os.path.join(PASTA, "daemon.sock")
    escuta = escutar(caminho)
    leitor = medidor.Leitor()
    daemon = Daemon(lambda: medidor.coletar(leitor), intervalo=args.intervalo,
                    achar=(lambda: args.porta) if args.porta else achar_porta, escuta=escuta, ler_mac=vigias.ler)
    for sinal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sinal, lambda *_: daemon.parar())
    entrada = None
    chave = rede.ler_chave(PASTA_WIFI)
    if chave:
        try:
            entrada = rede.Escuta(PASTA_WIFI, chave, daemon.chegou, registrar)
            registrar("Wi-Fi: esperando a placa na porta %d" % entrada.porta)
        except OSError as erro:
            registrar("Wi-Fi desligado: %s" % erro)
    try:
        daemon.rodar()
    finally:
        if entrada:
            entrada.fechar()
        escuta.close()
        os.unlink(caminho)


if __name__ == "__main__":
    main()
