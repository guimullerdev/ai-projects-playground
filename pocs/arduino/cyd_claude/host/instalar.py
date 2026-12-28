#!/usr/bin/env python3
"""Liga ou desliga os avisos do Claude Code para a placa, em ~/.claude/settings.json.

Uso: python3 instalar.py --dry-run | --instalar | --remover
"""
import argparse
import copy
import difflib
import json
import os
import shutil
import sys
import tempfile
import time

from daemon import PASTA

CONFIG = os.path.expanduser("~/.claude/settings.json")
GANCHO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gancho.py")
MARCA = "cyd-claude/gancho.py"  # identifica os hooks deste projeto
EVENTOS = {
    "Stop": None,
    "StopFailure": None,
    "PermissionRequest": None,
    "Notification": "permission_prompt",
    "PostToolUse": None,
    "PostToolUseFailure": None,
    "UserPromptSubmit": None,
    "Interrupt": None,
    "SessionEnd": None,
}


LIMITES = {"PermissionRequest": 24 * 3600 + 10}  # espera a resposta da placa; os outros so avisam


class ConfigInvalida(Exception):
    pass


def ler(caminho):
    """Retorna (texto, config). Recusa qualquer formato inesperado, para nao estragar o arquivo."""
    if not os.path.exists(caminho):
        return "", {}
    with open(caminho, encoding="utf-8") as f:
        texto = f.read()
    try:
        config = json.loads(texto)
    except ValueError as erro:
        raise ConfigInvalida("%s nao e um JSON valido: %s" % (caminho, erro))
    hooks = config.get("hooks", {}) if isinstance(config, dict) else None
    if not isinstance(hooks, dict) or not all(
            isinstance(grupos, list) and all(isinstance(g, dict) and isinstance(g.get("hooks"), list)
                                             and all(isinstance(h, dict) for h in g["hooks"]) for g in grupos)
            for grupos in hooks.values()):
        raise ConfigInvalida("%s tem hooks em um formato inesperado" % caminho)
    return texto, config


def sem_ganchos(config):
    """Copia da config sem os hooks deste projeto; os outros ficam como estao."""
    nova = copy.deepcopy(config)
    hooks = nova.get("hooks", {})
    mudou = False
    for evento in list(hooks):
        tirou = False
        for grupo in list(hooks[evento]):
            restantes = [h for h in grupo["hooks"] if MARCA not in str(h.get("command", ""))]
            if len(restantes) == len(grupo["hooks"]):
                continue
            tirou = mudou = True
            grupo["hooks"] = restantes
            if not restantes:
                hooks[evento].remove(grupo)
        if tirou and not hooks[evento]:
            del hooks[evento]
    if mudou and not hooks:
        del nova["hooks"]
    return nova


def com_ganchos(config, pasta):
    nova = sem_ganchos(config)
    comando = '/usr/bin/python3 -I -S "%s"' % os.path.join(pasta, "gancho.py")
    for evento, filtro in EVENTOS.items():
        grupo = {"matcher": filtro} if filtro else {}
        grupo["hooks"] = [{"type": "command", "command": comando, "timeout": LIMITES.get(evento, 5)}]
        nova.setdefault("hooks", {}).setdefault(evento, []).append(grupo)
    return nova


def formatar(config):
    return json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def gravar(caminho, texto_antigo, config, pasta):
    """Faz backup e troca o arquivo de uma vez. Retorna o caminho do backup."""
    caminho = os.path.realpath(caminho)  # preserva um eventual link simbolico
    backup = None
    os.makedirs(pasta, mode=0o700, exist_ok=True)
    if os.path.exists(caminho):
        backup = os.path.join(pasta, time.strftime("settings-%Y%m%d-%H%M%S.json"))
        shutil.copy2(caminho, backup)
        os.chmod(backup, 0o600)
        with open(caminho, encoding="utf-8") as f:
            if f.read() != texto_antigo:
                raise ConfigInvalida("o arquivo mudou durante a instalacao; rode de novo")
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    fd, temporario = tempfile.mkstemp(dir=os.path.dirname(caminho))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(formatar(config))
        if backup:
            shutil.copymode(caminho, temporario)
        os.replace(temporario, caminho)
    except BaseException:
        os.unlink(temporario)
        raise
    return backup


def executar(acao, caminho=CONFIG, pasta=PASTA):
    texto, atual = ler(caminho)
    nova = sem_ganchos(atual) if acao == "remover" else com_ganchos(atual, pasta)
    if acao == "dry-run":
        # So as linhas que mudam: o resto do arquivo pode ter dados privados.
        linhas = difflib.unified_diff(formatar(atual).splitlines(), formatar(nova).splitlines(),
                                      "antes", "depois", n=0, lineterm="")
        return "\n".join(linhas) or "Nada a mudar."
    if acao == "instalar":
        os.makedirs(pasta, mode=0o700, exist_ok=True)
        shutil.copyfile(GANCHO, os.path.join(pasta, "gancho.py"))
    mensagem = "Nada a mudar."
    if nova != atual:
        backup = gravar(caminho, texto, nova, pasta)
        mensagem = "Pronto. Backup: %s" % (backup or "nao havia arquivo")
    if acao == "remover" and os.path.exists(os.path.join(pasta, "gancho.py")):
        os.unlink(os.path.join(pasta, "gancho.py"))
    return mensagem


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    grupo = ap.add_mutually_exclusive_group(required=True)
    for acao, ajuda in (("dry-run", "mostra o que mudaria"), ("instalar", "liga os avisos"),
                        ("remover", "desliga os avisos")):
        grupo.add_argument("--" + acao, dest="acao", action="store_const", const=acao, help=ajuda)
    try:
        print(executar(ap.parse_args().acao))
    except ConfigInvalida as erro:
        sys.exit("Nada foi alterado: %s" % erro)


if __name__ == "__main__":
    main()
