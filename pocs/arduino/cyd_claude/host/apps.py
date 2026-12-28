#!/usr/bin/env python3
"""Instala, atualiza e remove apps na placa, sem gravar o firmware. O daemon precisa estar rodando.

Uso: python3 apps.py listar
     python3 apps.py instalar <pasta ou nome em ../../apps>
     python3 apps.py atualizar            reinstala os que tem versao diferente da biblioteca
     python3 apps.py remover <nome>
     python3 apps.py testar <pasta ou nome>  mostra as telas, sem usar a placa
"""
import argparse
import base64
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys

import icone
from medidor import ascii_puro

BIBLIOTECA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "apps")
PASTA = os.path.expanduser("~/Library/Application Support/cyd-claude")
ESPERA_DADOS = 20.0
INTERVALO_MIN, INTERVALO_PADRAO = 5, 60
SAIDA_MAX = 65536
TELAS_MAX, TELAS_BYTES = 4, 1850  # a mensagem inteira precisa caber em 2048 bytes
CORPO_H = 232
ALTURAS = {"titulo": 30, "texto": 22, "numero": 46, "linha": 26, "barra": 42, "grafico": 110, "botao": 64}
CORES = ("verde", "vermelho", "laranja", "cinza", "azul")


class Erro(Exception):
    pass


def id_valido(nome):
    return isinstance(nome, str) and re.fullmatch(r"[a-z0-9-]{1,16}", nome) is not None


def contraste(cor):
    """Contraste com branco, pela formula da WCAG."""
    def canal(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (canal(int(cor[i:i + 2], 16)) for i in (0, 2, 4))
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)


def ler_manifesto(pasta):
    try:
        with open(os.path.join(pasta, "app.json"), encoding="utf-8") as arquivo:
            m = json.load(arquivo)
    except (OSError, ValueError) as erro:
        raise Erro("app.json: %s" % erro)
    if not isinstance(m, dict) or not id_valido(m.get("id")):
        raise Erro("app.json: 'id' precisa ter de 1 a 16 letras minusculas, numeros ou '-'")
    for campo, maximo in (("nome", 8), ("versao", 8), ("resumo", 50)):
        valor = m.get(campo)
        if not isinstance(valor, str) or not 1 <= len(ascii_puro(valor)) <= maximo:
            raise Erro("app.json: '%s' precisa ter de 1 a %d letras" % (campo, maximo))
    cor = m.get("cor")
    if not isinstance(cor, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", cor):
        raise Erro("app.json: 'cor' precisa ser como #1D4ED8")
    if contraste(cor[1:]) < 4.5:
        raise Erro("app.json: a cor %s e clara demais para o texto branco" % cor)
    if type(m.get("intervalo", INTERVALO_PADRAO)) is not int:
        raise Erro("app.json: 'intervalo' precisa ser um numero inteiro de segundos")
    return m


def montar(pasta):
    """Mensagem que instala o app da pasta."""
    m = ler_manifesto(pasta)
    if not os.path.isfile(os.path.join(pasta, "dados.py")):
        raise Erro("falta o arquivo dados.py")
    try:
        desenho = icone.converter(os.path.join(pasta, "icone.png"))
    except (OSError, ValueError, subprocess.CalledProcessError) as erro:
        raise Erro("icone.png: %s" % erro)
    return {"tipo": "instalar", "app": m["id"], "nome": ascii_puro(m["nome"]), "versao": ascii_puro(m["versao"]),
            "resumo": ascii_puro(m["resumo"]), "cor": m["cor"][1:], "icone": base64.b64encode(desenho).decode("ascii")}


def intervalo(raiz, nome):
    try:
        return max(INTERVALO_MIN, ler_manifesto(os.path.join(raiz, nome)).get("intervalo", INTERVALO_PADRAO))
    except Erro:
        return INTERVALO_PADRAO


def _bloco(b):
    tipo = b.get("t") if isinstance(b, dict) else None
    if tipo not in ALTURAS:
        raise Erro("bloco desconhecido: %r" % tipo)
    novo = {"t": tipo}
    if tipo == "grafico":
        colunas = b.get("v")
        if not isinstance(colunas, list) or not 1 <= len(colunas) <= 7:
            raise Erro("grafico precisa ter de 1 a 7 colunas")
        try:
            novo["v"] = [[ascii_puro(str(r))[:5], round(float(v), 2), ascii_puro(str(x))[:5]] for r, v, x in colunas]
        except (TypeError, ValueError):
            raise Erro("cada coluna do grafico e [rotulo, numero, texto]")
        return novo
    novo["v"] = ascii_puro(str(b.get("v", "")))[:24]
    if tipo in ("linha", "barra"):
        novo["r"] = ascii_puro(str(b.get("r", "")))[:20]
    if tipo == "barra":
        try:
            novo["p"] = max(0, min(100, int(b.get("p", 0))))
        except (TypeError, ValueError):
            raise Erro("barra precisa de 'p' de 0 a 100")
    if tipo == "botao":
        novo["a"] = ascii_puro(str(b.get("a", "")))[:24]
    if b.get("cor") in CORES:
        novo["cor"] = b["cor"]
    return novo


def validar_telas(saida):
    telas = saida.get("telas") if isinstance(saida, dict) else None
    if not isinstance(telas, list) or not 1 <= len(telas) <= TELAS_MAX or not all(isinstance(t, list) for t in telas):
        raise Erro("esperava de 1 a %d telas" % TELAS_MAX)
    telas = [[_bloco(b) for b in tela] for tela in telas]
    for n, tela in enumerate(telas, 1):
        altura = sum(ALTURAS[b["t"]] for b in tela)
        if altura > CORPO_H:
            raise Erro("a tela %d tem %d px; cabem %d" % (n, altura, CORPO_H))
    if len(json.dumps(telas, separators=(",", ":"))) > TELAS_BYTES:
        raise Erro("telas grandes demais")
    return telas


def rodar_dados(pasta, acao="", espera=None):
    """Roda o dados.py em outro processo e retorna as telas validadas."""
    if not os.path.isfile(os.path.join(pasta, "dados.py")):
        raise Erro("app nao instalado neste Mac")
    p = subprocess.Popen([sys.executable, "dados.py"] + ([acao] if acao else []), cwd=pasta, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        saida, erros = p.communicate(timeout=espera or ESPERA_DADOS)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)  # junto com o que ele tiver aberto
        p.communicate()
        raise Erro("demorou demais")
    if p.returncode:
        linhas = erros.decode("utf-8", "replace").strip().splitlines()
        raise Erro(linhas[-1] if linhas else "saiu com codigo %d" % p.returncode)
    if len(saida) > SAIDA_MAX:
        raise Erro("saida grande demais")
    try:
        return validar_telas(json.loads(saida.decode("utf-8")))
    except ValueError:
        raise Erro("a saida nao e JSON")


def executar(raiz, nome, acao=""):
    if not id_valido(nome):
        raise Erro("nome invalido")
    return rodar_dados(os.path.join(raiz, nome), acao)


def pedir(mensagem, pasta=PASTA, espera=30.0):
    """Manda um pedido ao daemon e devolve as respostas, uma a uma, ate ele fechar."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.settimeout(espera)
        try:
            s.connect(os.path.join(pasta, "daemon.sock"))
            s.sendall(json.dumps(mensagem).encode() + b"\n")
            for linha in s.makefile("rb"):
                yield json.loads(linha.decode("utf-8"))
        except socket.timeout:
            raise Erro("a placa demorou demais para responder")
        except OSError:
            raise Erro("o daemon nao esta rodando: python3 host/daemon.py")
    finally:
        s.close()


def pedir_app(corpo):
    for resposta in pedir({"comando": "app", "corpo": corpo}):
        if resposta.get("erro"):
            raise Erro(resposta["erro"])
        return resposta
    raise Erro("o daemon fechou sem responder")


def achar(nome):
    return nome if os.path.isdir(nome) else os.path.join(BIBLIOTECA, nome)


def copiar(origem, raiz, nome):
    """Deixa uma copia fora do repositorio, que e a que o daemon roda."""
    os.makedirs(raiz, mode=0o700, exist_ok=True)
    destino, novo = os.path.join(raiz, nome), os.path.join(raiz, nome + ".novo")
    shutil.rmtree(novo, ignore_errors=True)
    shutil.copytree(origem, novo, ignore=shutil.ignore_patterns("__pycache__", ".*"))
    if os.path.isfile(os.path.join(destino, "config.json")):  # escolhas do usuario sobrevivem a atualizacao
        shutil.copy2(os.path.join(destino, "config.json"), novo)
    shutil.rmtree(destino, ignore_errors=True)
    os.rename(novo, destino)


def instalar(origem):
    mensagem = montar(origem)
    pedir_app(mensagem)
    copiar(origem, os.path.join(PASTA, "apps"), mensagem["app"])
    return mensagem


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("comando", choices=("listar", "instalar", "atualizar", "remover", "testar"))
    ap.add_argument("app", nargs="?")
    args = ap.parse_args()
    if args.comando in ("instalar", "remover", "testar") and not args.app:
        ap.error("diga qual app")
    try:
        if args.comando == "listar":
            r = pedir_app({"tipo": "apps"})
            for nome, versao, instalado, oculto in r["apps"]:
                print("%-16s %-8s %s%s" % (nome, versao, "instalado" if instalado else "integrado",
                                           ", oculto" if oculto else ""))
            print("Sistema %s, %d KB livres para apps, %d KB de memoria livre (maior bloco: %d KB)" % (
                r["sistema"], r["livre"] // 1024, r["ram"] // 1024, r["bloco"] // 1024))
        elif args.comando == "instalar":
            m = instalar(achar(args.app))
            print("%s %s instalado." % (m["nome"], m["versao"]))
        elif args.comando == "atualizar":
            for nome, versao, instalado, _ in pedir_app({"tipo": "apps"})["apps"]:
                origem = os.path.join(BIBLIOTECA, nome)
                if instalado and os.path.isdir(origem) and ler_manifesto(origem)["versao"] != versao:
                    print("%s: %s -> %s" % (nome, versao, instalar(origem)["versao"]))
        elif args.comando == "remover":
            if not id_valido(args.app):
                raise Erro("nome invalido")
            pedir_app({"tipo": "remover", "app": args.app})
            shutil.rmtree(os.path.join(PASTA, "apps", args.app), ignore_errors=True)
            print("%s removido." % args.app)
        else:
            pasta = achar(args.app)
            montar(pasta)
            print(json.dumps(rodar_dados(pasta), indent=1))
    except Erro as erro:
        sys.exit("Erro: %s" % erro)


if __name__ == "__main__":
    main()
