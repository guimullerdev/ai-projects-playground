#!/usr/bin/env python3
"""Converte icones PNG para o formato da placa: 48x48, 1 bit por pixel.

Uso: python3 icone.py   gera ../icones.h a partir de ../icones/*.png
"""
import glob
import os
import struct
import subprocess
import tempfile
import zlib

LADO = 48
TAMANHO = LADO * LADO // 8


def ler_png(dados):
    """Retorna (largura, altura, pixels RGBA) de um PNG de 8 bits sem entrelacamento."""
    if dados[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("nao e um PNG")
    pos, idat, largura = 8, b"", 0
    while pos < len(dados):
        tam, tipo = struct.unpack(">I4s", dados[pos:pos + 8])
        corpo = dados[pos + 8:pos + 8 + tam]
        if tipo == b"IHDR":
            largura, altura, bits, cor, _, _, entrelacado = struct.unpack(">IIBBBBB", corpo)
        elif tipo == b"IDAT":
            idat += corpo
        pos += tam + 12
    canais = {0: 1, 2: 3, 4: 2, 6: 4}.get(cor)
    if bits != 8 or entrelacado or not canais:
        raise ValueError("formato de PNG nao aceito: use 8 bits por canal, sem paleta")
    cru, passo = zlib.decompress(idat), largura * canais
    anterior, pixels = bytearray(passo), []
    for y in range(altura):
        filtro = cru[y * (passo + 1)]
        linha = bytearray(cru[y * (passo + 1) + 1:(y + 1) * (passo + 1)])
        for i in range(passo):
            a = linha[i - canais] if i >= canais else 0
            b = anterior[i]
            c = anterior[i - canais] if i >= canais else 0
            if filtro == 1:
                soma = a
            elif filtro == 2:
                soma = b
            elif filtro == 3:
                soma = (a + b) // 2
            elif filtro == 4:
                p = a + b - c
                soma = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            else:
                soma = 0
            linha[i] = (linha[i] + soma) & 255
        anterior = linha
        for x in range(largura):
            v = linha[x * canais:(x + 1) * canais]
            rgb = tuple(v[:3]) if canais >= 3 else (v[0],) * 3
            pixels.append(rgb + (v[-1] if canais in (2, 4) else 255,))
    return largura, altura, pixels


def converter(caminho):
    """Com transparencia, desenha o que e opaco; sem ela, desenha o que e escuro."""
    with tempfile.TemporaryDirectory() as pasta:
        menor = os.path.join(pasta, "i.png")
        subprocess.run(["/usr/bin/sips", "-s", "format", "png", "-z", str(LADO), str(LADO), caminho, "--out", menor],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with open(menor, "rb") as arquivo:
            _, _, pixels = ler_png(arquivo.read())
    transparente = any(p[3] < 128 for p in pixels)
    ligados = [p[3] >= 128 if transparente else sum(p[:3]) < 384 for p in pixels]
    return bytes(sum(ligados[i + n] << (7 - n) for n in range(8)) for i in range(0, len(ligados), 8))


def main():
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    saida = ["// Gerado por host/icone.py a partir de icones/*.png. Nao edite.", "#pragma once", "#include <stdint.h>"]
    for caminho in sorted(glob.glob(os.path.join(base, "icones", "*.png"))):
        nome = os.path.splitext(os.path.basename(caminho))[0]
        dados = converter(caminho)
        saida.append("const uint8_t ICONE_%s[%d] = {" % (nome.upper(), TAMANHO))
        saida += ["  " + " ".join("0x%02x," % b for b in dados[i:i + 16]) for i in range(0, TAMANHO, 16)]
        saida.append("};")
    with open(os.path.join(base, "icones.h"), "w") as arquivo:
        arquivo.write("\n".join(saida) + "\n")


if __name__ == "__main__":
    main()
