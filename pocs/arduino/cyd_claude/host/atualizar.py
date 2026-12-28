#!/usr/bin/env python3
"""Compila o firmware e grava na placa pela conexao do daemon, por Wi-Fi ou cabo. Precisa de um toque na placa.

Uso: python3 atualizar.py [--bin arquivo.bin]
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

import apps

SKETCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CLI = "/Applications/Arduino IDE.app/Contents/Resources/app/lib/backend/resources/arduino-cli"
PLACA = "esp32:esp32:esp32:UploadSpeed=115200,PartitionScheme=min_spiffs"
FASES = {"tocar": "Toque em ATUALIZAR na placa.", "enviar": "Enviando...", "fechar": "Conferindo...",
         "reiniciar": "Gravado. Esperando a placa voltar..."}


def versao():
    with open(os.path.join(SKETCH, "base.h"), encoding="utf-8") as arquivo:
        return re.search(r'#define SISTEMA_VERSAO "([^"]+)"', arquivo.read()).group(1)


def compilar(pasta):
    r = subprocess.run([CLI, "compile", "--fqbn", PLACA, "--output-dir", pasta, SKETCH], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT)
    if r.returncode:
        raise apps.Erro("nao compilou:\n" + r.stdout.decode("utf-8", "replace")[-2000:])
    return os.path.join(pasta, "cyd_claude.ino.bin")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bin", help="usa um firmware ja compilado")
    args = ap.parse_args()
    try:
        with tempfile.TemporaryDirectory() as pasta:
            if not args.bin:
                print("Compilando a versao %s..." % versao(), flush=True)
            caminho = os.path.abspath(args.bin) if args.bin else compilar(pasta)
            for r in apps.pedir({"comando": "firmware", "caminho": caminho, "versao": versao()}, espera=300):
                if r.get("erro"):
                    raise apps.Erro(r["erro"])
                if r.get("fase") == "pronto":
                    print("Pronto: a placa esta na versao %s." % r.get("sistema"))
                    return
                if "fase" in r:
                    print(FASES.get(r["fase"], r["fase"]), flush=True)
                elif r["p"] % 10 == 0:
                    print("%d%%" % r["p"], flush=True)
            raise apps.Erro("o daemon parou no meio")
    except apps.Erro as erro:
        sys.exit("Erro: %s" % erro)
    except KeyboardInterrupt:
        sys.exit("\nInterrompido aqui, mas o daemon continua o envio. Para cancelar, reinicie o daemon.")


if __name__ == "__main__":
    main()
