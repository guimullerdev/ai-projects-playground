#!/usr/bin/env python3
"""Soma o uso do Claude Code a partir dos registros locais.

So le numeros e nomes de projeto; nenhuma credencial e lida.
Quem envia os dados para a placa e o daemon.py.
Uso: python3 medidor.py --json
"""
import argparse
import glob
import json
import os
import unicodedata
from datetime import datetime, timedelta

RAIZ = os.path.expanduser("~/.claude/projects")
DIAS = 7
MAX_PROJETOS = 5


def nome_projeto(cwd):
    """Nome do repositorio que contem cwd (worktrees contam para o repo original)."""
    if not cwd:
        return "?"
    cwd = cwd.split("/.claude/worktrees/")[0]
    pasta = cwd
    while pasta not in ("/", ""):
        if os.path.exists(os.path.join(pasta, ".git")):
            return os.path.basename(pasta)
        pasta = os.path.dirname(pasta)
    return os.path.basename(cwd) or "?"


def ascii_puro(texto):
    """A fonte da tela nao tem acentos."""
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()


def ler_registro(linha):
    """Retorna (id, uso) de uma linha do registro, ou None se nao for uma resposta."""
    if '"usage"' not in linha:
        return None
    try:
        obj = json.loads(linha)
        if obj.get("type") != "assistant":
            return None
        msg = obj["message"]
        uso = msg["usage"]
        quando = datetime.fromisoformat(obj["timestamp"].replace("Z", "+00:00")).astimezone()
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    chave = (msg.get("id") or obj.get("uuid"), obj.get("requestId"))
    return chave, {
        "dia": quando.date(),
        "cwd": obj.get("cwd"),
        "entrada": (uso.get("input_tokens") or 0) + (uso.get("cache_creation_input_tokens") or 0),
        "saida": uso.get("output_tokens") or 0,
        "cache": uso.get("cache_read_input_tokens") or 0,
    }


class Leitor:
    """Le os registros e so reabre arquivos que mudaram."""

    def __init__(self, raiz=RAIZ):
        self.raiz = raiz
        self.arquivos = {}

    def registros(self, hoje):
        inicio = datetime.combine(hoje - timedelta(days=DIAS - 1), datetime.min.time()).timestamp()
        atuais = {}
        for caminho in glob.glob(os.path.join(self.raiz, "**", "*.jsonl"), recursive=True):
            try:
                st = os.stat(caminho)
                if st.st_mtime < inicio:
                    continue
                versao = (st.st_mtime_ns, st.st_size)
                antigo = self.arquivos.get(caminho)
                if antigo and antigo[0] == versao:
                    atuais[caminho] = antigo
                    continue
                with open(caminho, encoding="utf-8", errors="ignore") as f:
                    lidos = dict(r for r in map(ler_registro, f) if r)
                atuais[caminho] = (versao, lidos)
            except OSError:
                continue  # arquivo removido durante a leitura
        self.arquivos = atuais
        # A mesma resposta aparece em varias linhas (e em sessoes bifurcadas): conta uma vez.
        unicos = {}
        for _, lidos in atuais.values():
            unicos.update(lidos)
        return list(unicos.values())


def resumir(registros, hoje):
    def total(itens):
        return {
            "entrada": sum(r["entrada"] for r in itens),
            "saida": sum(r["saida"] for r in itens),
            "cache": sum(r["cache"] for r in itens),
            "respostas": len(itens),
        }

    dias = [hoje - timedelta(days=n) for n in range(DIAS - 1, -1, -1)]
    semana = [r for r in registros if dias[0] <= r["dia"] <= hoje]
    por_dia = {d: 0 for d in dias}
    por_projeto = {}
    nomes = {}
    for r in semana:
        novos = r["entrada"] + r["saida"]
        por_dia[r["dia"]] += novos
        nome = nomes.setdefault(r["cwd"], None) or nome_projeto(r["cwd"])
        nomes[r["cwd"]] = nome
        por_projeto[nome] = por_projeto.get(nome, 0) + novos
    ordenados = sorted(por_projeto.items(), key=lambda p: -p[1])[:MAX_PROJETOS]
    letras = "STQQSSD"
    return {
        "hoje": total([r for r in semana if r["dia"] == hoje]),
        "semana": total(semana),
        "dias": [[letras[d.weekday()], por_dia[d]] for d in dias],
        "projetos": [[ascii_puro(n)[:24], t] for n, t in ordenados],
    }


def coletar(leitor):
    agora = datetime.now()
    dados = resumir(leitor.registros(agora.date()), agora.date())
    return {"hora": agora.strftime("%H:%M"), "dados": dados}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", required=True, help="mostra os dados, sem usar a placa")
    ap.parse_args()
    print(json.dumps(coletar(Leitor()), indent=2))


if __name__ == "__main__":
    main()
