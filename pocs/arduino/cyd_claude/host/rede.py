"""Conexao da placa por Wi-Fi: TLS com um certificado proprio.

A placa so aceita o certificado gravado nela pelo USB, e o Mac so aceita quem mandar a chave gravada junto.
"""
import hmac
import json
import os
import secrets
import socket
import ssl
import subprocess
import threading

PORTA = 47800
NOME = "cyd-claude"  # nome no certificado, que a placa confere
PRAZO_ENTRADA = 5.0  # para a placa completar o TLS e se identificar
OLA_MAX = 512


def _escrever(caminho, texto):
    fd = os.open(caminho + ".novo", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as arquivo:
        arquivo.write(texto)
    os.replace(caminho + ".novo", caminho)


def _openssl(*args):
    return subprocess.run(("/usr/bin/openssl",) + args, check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE).stdout.decode("ascii")


def criar_certificado(pasta):
    """Cria o certificado se ele ainda nao existir e o retorna em PEM."""
    os.makedirs(pasta, mode=0o700, exist_ok=True)
    os.chmod(pasta, 0o700)
    cert, chave = os.path.join(pasta, "cert.pem"), os.path.join(pasta, "key.pem")
    if not (os.path.exists(cert) and os.path.exists(chave)):
        _escrever(chave, _openssl("ecparam", "-name", "prime256v1", "-genkey", "-noout"))
        _escrever(cert, _openssl("req", "-new", "-x509", "-sha256", "-key", chave, "-days", "3650",
                                 "-subj", "/CN=" + NOME))
    with open(cert) as arquivo:
        return arquivo.read()


def nova_chave():
    return secrets.token_hex(32)


def salvar_chave(pasta, chave):
    _escrever(os.path.join(pasta, "chave"), chave)


def ler_chave(pasta):
    """Retorna None se o Wi-Fi ainda nao foi configurado."""
    try:
        with open(os.path.join(pasta, "chave")) as arquivo:
            return arquivo.read().strip() or None
    except FileNotFoundError:
        return None


def esquecer(pasta):
    for nome in ("chave", "key.pem", "cert.pem"):
        try:
            os.unlink(os.path.join(pasta, nome))
        except FileNotFoundError:
            pass


class Conexao:
    """Placa ja identificada. As operacoes nunca bloqueiam."""

    def __init__(self, tls, endereco, resto=b""):
        self.tls, self.endereco, self.resto = tls, endereco, resto
        tls.setblocking(False)

    def fileno(self):
        return self.tls.fileno()

    def ler(self):
        """Retorna o que chegou, que pode ser nada. Lanca OSError se a conexao caiu."""
        dados, self.resto = self.resto, b""
        while len(dados) < 65536:
            try:
                pedaco = self.tls.recv(4096)
            except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
                break
            if not pedaco:
                raise OSError("conexao fechada")
            dados += pedaco
        return dados

    def escrever(self, dados):
        try:
            return self.tls.send(dados)
        except (ssl.SSLWantReadError, ssl.SSLWantWriteError):
            return 0

    def fechar(self):
        self.tls.close()


class Escuta:
    """Espera a placa em outra thread e entrega em `chegou` so quem provou ter a chave."""

    def __init__(self, pasta, chave, chegou, registrar, porta=PORTA, endereco="0.0.0.0"):
        self.chave, self.chegou, self.registrar = chave.encode("ascii"), chegou, registrar
        self.contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.contexto.options |= ssl.OP_NO_SSLv3 | ssl.OP_NO_TLSv1 | ssl.OP_NO_TLSv1_1
        self.contexto.load_cert_chain(os.path.join(pasta, "cert.pem"), os.path.join(pasta, "key.pem"))
        self.contexto.set_ecdh_curve("prime256v1")
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind((endereco, porta))
            self.socket.listen(4)
            self.socket.settimeout(0.5)  # para perceber o fechar()
        except OSError:
            self.socket.close()
            raise
        self.porta = self.socket.getsockname()[1]
        self.parada = threading.Event()
        self.thread = threading.Thread(target=self._rodar, daemon=True)
        self.thread.start()

    def _rodar(self):
        while not self.parada.is_set():
            try:
                cru, (ip, _) = self.socket.accept()
            except socket.timeout:
                continue
            except OSError:
                self.parada.wait(0.5)
                continue
            # Um socket parado nao pode segurar os outros alem do prazo.
            corte = threading.Timer(PRAZO_ENTRADA, self._cortar, (cru.dup(),))
            corte.daemon = True
            corte.start()
            try:
                conexao = self._identificar(cru, ip)
            except (OSError, ValueError) as erro:
                self.registrar("Wi-Fi: conexao recusada de %s: %s" % (ip, erro))
                cru.close()
                continue
            finally:
                corte.cancel()
                corte.args[0].close()
            self.chegou(conexao)

    @staticmethod
    def _cortar(copia):
        try:
            copia.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def _identificar(self, cru, ip):
        cru.settimeout(PRAZO_ENTRADA)
        cru.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        tls = self.contexto.wrap_socket(cru, server_side=True)
        try:
            dados = b""
            while b"\n" not in dados:
                pedaco = tls.recv(OLA_MAX)
                if not pedaco or len(dados) > OLA_MAX:
                    raise ValueError("sem identificacao")
                dados += pedaco
            linha, _, resto = dados.partition(b"\n")
            msg = json.loads(linha.decode("utf-8"))
            chave = msg.get("chave") if isinstance(msg, dict) else None
            if not isinstance(chave, str) or not hmac.compare_digest(chave.encode("utf-8"), self.chave):
                raise ValueError("chave errada")
            return Conexao(tls, ip, resto)
        except (OSError, ValueError):
            tls.close()
            raise

    def fechar(self):
        self.parada.set()
        self.thread.join(PRAZO_ENTRADA + 1)
        self.socket.close()
