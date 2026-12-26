#!/usr/bin/env python3
"""Unico dono da serial do CYD: envia o uso e os alertas do Claude Code e recebe os toques.

Uso: python3 daemon.py [--porta /dev/cu.usbserial-110] [--intervalo 15]
"""
import argparse
import fcntl
import glob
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

import medidor
from alertas import Alertas

PASTA = os.path.expanduser("~/Library/Application Support/cyd-claude")
LINHA_MAX = 2048
ESPERA_OK = 3.0
RECONECTAR = 2.0
ESPERA_GANCHO = 1.0
GANCHO_MAX = 16384
MAX_REINICIOS = 3  # por conexao, para nao insistir com um aparelho que nao e a placa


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
                 reiniciar=reiniciar, escuta=None):
        self.coletar, self.achar = coletar, achar
        self.intervalo, self.registrar = intervalo, registrar
        self.reiniciar = reiniciar
        self.escuta = escuta
        self.clientes = {}  # conexao do gancho -> (bytes recebidos, prazo)
        self.alertas = Alertas()
        self.falhas = 0  # envios seguidos sem confirmacao nesta conexao
        self.parado = threading.Event()
        self.coletas = queue.Queue()
        self.acorda_r, self.acorda_w = os.pipe()
        for fd in (self.acorda_r, self.acorda_w):
            os.set_blocking(fd, False)
        self.fd = self.porta = self.uso = self.estado = None
        self.linhas, self.saida = Linhas(), b""
        self.proximo_id = 0
        self.pendentes = set()  # o que a placa ainda precisa receber: "alertas" e "uso"
        self.esperando = None  # (id, prazo, tipo) da ultima mensagem sem confirmacao
        self.reconectar_em = 0.0

    # A leitura dos registros roda em outra thread, para nao atrasar os toques.
    def _coletor(self):
        while not self.parado.is_set():
            try:
                self.coletas.put(self.coletar())
                self._acordar()
            except Exception as erro:  # um registro estranho nao pode derrubar o daemon
                self.registrar("erro ao somar o uso: %r" % erro)
            self.parado.wait(self.intervalo)

    def _acordar(self):
        try:
            os.write(self.acorda_w, b"x")
        except BlockingIOError:
            pass  # ja ha um aviso pendente

    def parar(self):
        self.parado.set()
        self._acordar()

    def rodar(self):
        coletor = threading.Thread(target=self._coletor, daemon=True)
        coletor.start()
        try:
            while not self.parado.is_set():
                self._passo()
        finally:
            self.parado.set()
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            for conexao in self.clientes:
                conexao.close()

    def _mudar_estado(self, novo):
        if novo != self.estado:
            self.estado = novo
            self.registrar(novo)

    def _passo(self):
        if self.fd is None and time.monotonic() >= self.reconectar_em:
            self._conectar()
        serial = [] if self.fd is None else [self.fd]
        ganchos = [self.escuta] + list(self.clientes) if self.escuta else []
        espera = 0.5
        if self.esperando:
            espera = min(espera, max(0.0, self.esperando[1] - time.monotonic()))
        prontos, livres, _ = select.select([self.acorda_r] + serial + ganchos,
                                           serial if self.saida else [], [], espera)
        self._ler_ganchos(prontos)
        if self.acorda_r in prontos:
            os.read(self.acorda_r, 1024)
            while not self.coletas.empty():
                self.uso = self.coletas.get()
            self._agendar("uso")
        if self.fd is None:
            return
        try:
            if self.fd in prontos:
                pedaco = os.read(self.fd, 4096)
                if not pedaco:
                    raise OSError("porta desconectada")
                for msg in self.linhas.receber(pedaco):
                    self._tratar(msg)
            if self.fd in livres and self.saida:
                self.saida = self.saida[os.write(self.fd, self.saida):]
            if not os.path.exists(self.porta):
                raise OSError("porta desconectada")
        except BlockingIOError:
            pass
        except OSError as erro:
            self._desconectar(erro)
            return
        if self.esperando and time.monotonic() > self.esperando[1]:
            self._sem_resposta()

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
                self._evento(dados.partition(b"\n")[0])
            elif agora < prazo:
                continue
            conexao.close()
            del self.clientes[conexao]

    def _evento(self, linha):
        try:
            msg = json.loads(linha.decode("utf-8"))
        except ValueError:
            return
        if isinstance(msg, dict) and self.alertas.evento(msg):
            self._mostrar_alerta()

    def _mostrar_alerta(self):
        a = self.alertas.mensagem()
        self.registrar("alertas: %d%s" % (a["total"], " (%s, %s)" % (a["estado"], a["projeto"]) if a["total"] else ""))
        self._agendar("alertas")

    def _sem_resposta(self):
        """Tenta de novo; a cada segunda falha seguida, reinicia a placa."""
        self.falhas += 1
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

    def _conectar(self):
        self.reconectar_em = time.monotonic() + RECONECTAR
        self.porta = self.achar()
        if not self.porta:
            self._mudar_estado("aguardando placa")
            return
        try:
            self.fd = abrir(self.porta)
        except OSError as erro:
            self._mudar_estado("aguardando placa: %s" % erro)
            return
        self.linhas, self.falhas = Linhas(), 0
        self._enviar_tudo()

    def _desconectar(self, erro):
        os.close(self.fd)
        self.fd, self.saida, self.esperando = None, b"", None
        self.reconectar_em = time.monotonic() + RECONECTAR
        self._mudar_estado("aguardando placa: %s" % erro)

    def _agendar(self, tipo):
        self.pendentes.add(tipo)
        self._enviar()

    def _enviar_tudo(self):
        self.esperando, self.saida = None, b""
        self.pendentes = {"alertas", "uso"}
        self._enviar()

    def _enviar(self):
        """Envia um item pendente por vez, com o conteudo atual; alertas primeiro."""
        if self.fd is None or self.esperando:
            return
        if "alertas" in self.pendentes:
            tipo, corpo = "alertas", self.alertas.mensagem()
        elif "uso" in self.pendentes and self.uso is not None:
            tipo, corpo = "uso", self.uso
        else:
            return
        self.pendentes.discard(tipo)
        self.proximo_id += 1
        # O \n inicial encerra qualquer linha que tenha ficado pela metade na placa.
        self.saida = b"\n" + json.dumps(dict(corpo, tipo=tipo, id=self.proximo_id),
                                        separators=(",", ":")).encode("ascii") + b"\n"
        self.esperando = (self.proximo_id, time.monotonic() + ESPERA_OK, tipo)

    def _tratar(self, msg):
        tipo = msg["tipo"]
        if tipo == "ok":
            if self.esperando and msg.get("id") == self.esperando[0]:
                self.esperando, self.falhas = None, 0
                self._mudar_estado("placa conectada")
                self._enviar()
        elif tipo == "pronto":
            self.registrar("placa iniciou")
            self._enviar_tudo()
        elif tipo == "toque":
            self.registrar("toque x=%s y=%s ms=%s" % (msg.get("x"), msg.get("y"), msg.get("ms")))
        elif tipo == "dispensar":
            if self.alertas.dispensar(msg.get("n")):
                self._mostrar_alerta()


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
                    achar=(lambda: args.porta) if args.porta else achar_porta, escuta=escuta)
    for sinal in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sinal, lambda *_: daemon.parar())
    try:
        daemon.rodar()
    finally:
        escuta.close()
        os.unlink(caminho)


if __name__ == "__main__":
    main()
