#!/usr/bin/env python3
"""Grava o Wi-Fi na placa pelo cabo USB e confere se ela chega ao Mac pela rede.

Uso: python3 configurar_wifi.py             pergunta o nome e a senha da rede
     python3 configurar_wifi.py --esquecer  apaga o Wi-Fi da placa e do Mac
"""
import argparse
import getpass
import json
import os
import queue
import select
import socket
import subprocess
import sys
import time

import daemon
import rede

TENTATIVAS = 4
ESPERA_REDE = 60.0
ESTADOS = {"sem_wifi": "tentando entrar na rede (confira o nome e a senha se demorar)",
           "sem_mac": "entrou na rede e esta procurando o Mac", "ligado": "ligada ao Mac"}


class Erro(Exception):
    pass


def nome_do_mac():
    try:
        nome = subprocess.run(["/usr/sbin/scutil", "--get", "LocalHostName"], check=True,
                              stdout=subprocess.PIPE).stdout.decode().strip()
    except (OSError, subprocess.CalledProcessError):
        nome = ""
    return nome or socket.gethostname().split(".")[0]


def ip_do_mac():
    """IP da rede em uso, para quando a rede nao deixar procurar pelo nome. Nada e enviado."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def validar(ssid, senha):
    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        raise Erro("O nome da rede precisa ter de 1 a 32 bytes.")
    if senha and not 8 <= len(senha.encode("utf-8")) <= 63:
        raise Erro("A senha precisa ter de 8 a 63 caracteres, ou ficar vazia em uma rede aberta.")


def montar(ssid, senha, host, ip, chave, cert, porta=rede.PORTA):
    linha = json.dumps({"tipo": "wifi", "id": 1, "ssid": ssid, "senha": senha, "host": host, "ip": ip,
                        "porta": porta, "chave": chave, "cert": cert}, separators=(",", ":")).encode("ascii")
    if len(linha) > daemon.LINHA_MAX:
        raise Erro("A configuracao nao cabe em uma mensagem.")
    return linha


class Placa:
    def __init__(self, porta):
        self.fd, self.linhas = daemon.abrir(porta), daemon.Linhas()

    def ler(self, limite):
        if not select.select([self.fd], [], [], limite)[0]:
            return []
        return self.linhas.receber(os.read(self.fd, 4096))

    def gravar(self, linha, espera=4.0):
        """Envia ate a placa confirmar: ela pode estar reiniciando quando a porta abre."""
        for _ in range(TENTATIVAS):
            saida, fim = b"\n" + linha + b"\n", time.monotonic() + espera
            while time.monotonic() < fim:
                if saida and select.select([], [self.fd], [], 0.2)[1]:
                    saida = saida[os.write(self.fd, saida):]
                for m in self.ler(0.05 if saida else 0.2):
                    if m["tipo"] == "ok" and m.get("id") == 1:
                        if m.get("erro"):
                            raise Erro("A placa recusou a configuracao: %s" % m["erro"])
                        return
        raise Erro("A placa nao confirmou. O firmware novo ja foi gravado nela?")

    def fechar(self):
        os.close(self.fd)


def conferir(placa, chegadas, limite=ESPERA_REDE):
    """Espera a placa chegar pela rede, mostrando em que etapa ela esta."""
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        for msg in placa.ler(0.2):
            if msg["tipo"] == "wifi" and msg.get("estado") in ESTADOS:
                print("Placa: " + ESTADOS[msg["estado"]], flush=True)
        try:
            conexao = chegadas.get_nowait()
        except queue.Empty:
            continue
        conexao.fechar()
        return True
    return False


def configurar(placa, pasta):
    ssid = input("Nome da rede Wi-Fi (2,4 GHz): ")
    senha = getpass.getpass("Senha (nao aparece na tela): ")
    validar(ssid, senha)
    chave, cert = rede.nova_chave(), rede.criar_certificado(pasta)
    chegadas = queue.Queue()
    try:
        escuta = rede.Escuta(pasta, chave, chegadas.put, print)
    except OSError as erro:
        raise Erro("Nao deu para abrir a porta %d: %s" % (rede.PORTA, erro))
    try:
        placa.gravar(montar(ssid, senha, nome_do_mac(), ip_do_mac(), chave, cert))
        rede.salvar_chave(pasta, chave)
        print("Gravado. Conferindo a conexao; se o macOS perguntar, permita conexoes de entrada.", flush=True)
        if not conferir(placa, chegadas):
            raise Erro("A placa nao chegou ao Mac em %d s. Confira se os dois estao na mesma rede, se ela tem "
                       "2,4 GHz e se o firewall permite o Python." % ESPERA_REDE)
        print("Pronto: a placa chegou ao Mac por Wi-Fi. Rode o daemon e ligue a placa no powerbank.")
    finally:
        escuta.fechar()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--porta", help="porta serial (padrao: detecta sozinho)")
    ap.add_argument("--esquecer", action="store_true", help="apaga o Wi-Fi da placa e do Mac")
    args = ap.parse_args()
    trava = daemon.travar(os.path.join(daemon.PASTA, "daemon.lock"))
    if trava is None:
        sys.exit("Pare o daemon antes: ele esta usando a porta da placa.")
    porta = args.porta or daemon.achar_porta()
    if not porta:
        sys.exit("Placa nao encontrada. Conecte-a no Mac com um cabo USB de dados.")
    try:
        placa = Placa(porta)
    except OSError as erro:
        sys.exit("Nao deu para abrir a placa: %s" % erro)
    try:
        if args.esquecer:
            placa.gravar(json.dumps({"tipo": "wifi", "id": 1, "ssid": ""}).encode("ascii"))
            rede.esquecer(daemon.PASTA_WIFI)
            print("Wi-Fi apagado da placa e do Mac.")
        else:
            configurar(placa, daemon.PASTA_WIFI)
    except (Erro, OSError, subprocess.CalledProcessError) as erro:
        sys.exit(str(erro))
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nCancelado.")
    finally:
        placa.fechar()


if __name__ == "__main__":
    main()
