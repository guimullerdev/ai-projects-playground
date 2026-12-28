"""Decide os avisos de bateria, disco e processador do Mac."""
import os
import re
import shutil
import subprocess
import time

MAX_TEXTO = 22
ESPERA_CPU = 30 * 60  # segundos entre dois avisos do processador


def interpretar_pmset(texto):
    """Saida de `pmset -g batt` -> (bateria em % ou None, na tomada)."""
    bateria = re.search(r"InternalBattery.*?(\d+)%", texto)
    linhas = texto.splitlines()
    tomada = bool(linhas) and "AC Power" in linhas[0]
    return int(bateria.group(1)) if bateria else None, tomada


def ler():
    """Le o Mac. A fonte que falhar fica com None."""
    bateria, tomada, disco, carga = None, False, None, None
    try:
        saida = subprocess.run(["/usr/bin/pmset", "-g", "batt"], capture_output=True,
                               text=True, timeout=5, check=True).stdout
        bateria, tomada = interpretar_pmset(saida)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    try:
        uso = shutil.disk_usage(os.path.expanduser("~"))
        disco = int(100 * (uso.total - uso.free) / uso.total)
    except (OSError, ZeroDivisionError):
        pass
    try:
        carga = os.getloadavg()[1]
    except OSError:
        pass
    return {"bateria": bateria, "tomada": tomada, "disco": disco,
            "carga": carga, "nucleos": os.cpu_count()}


def _texto_carga(carga, nucleos):
    for formato in ("Carga %.1f em %d nucleos", "Carga %.0f em %d nucleos"):
        texto = formato % (carga, nucleos)
        if len(texto) <= MAX_TEXTO:
            return texto
    return ("Carga %.0f, %d nucleos" % (carga, nucleos))[:MAX_TEXTO]


class Vigias:
    def __init__(self, relogio=time.monotonic):
        self.relogio = relogio
        self.fila = {}  # regra -> aviso, em ordem de chegada
        self.numero = 0
        self.bateria = 0  # ultimo limite ja avisado: 0, 20 ou 10
        self.disco = False  # ja avisou e ainda nao melhorou
        self.cpu_melhorou = True
        self.cpu_hora = None

    def _novo(self, regra, titulo, texto, nivel="atencao"):
        self.numero += 1
        self.fila.pop(regra, None)
        self.fila[regra] = {"n": self.numero, "titulo": titulo, "texto": texto,
                            "nivel": nivel, "app": "mac"}

    def _bateria(self, pct, tomada):
        if pct is None:
            return
        if tomada or pct > 25:
            self.bateria = 0
            self.fila.pop("bateria", None)
            return
        texto = "%d%%, fora da tomada" % pct
        if pct <= 10 and self.bateria != 10:
            self.bateria = 10
            self._novo("bateria", "Bateria no fim", texto, "erro")
        elif pct <= 20 and not self.bateria:
            self.bateria = 20
            self._novo("bateria", "Bateria fraca", texto)

    def _disco(self, pct):
        if pct is None:
            return
        if pct < 88:
            self.disco = False
            self.fila.pop("disco", None)
        elif pct >= 90 and not self.disco:
            self.disco = True
            self._novo("disco", "Disco quase cheio", "%d%% em uso" % pct)

    def _processador(self, carga, nucleos):
        if carga is None or not nucleos:
            return
        if carga < 0.7 * nucleos:
            self.cpu_melhorou = True
            self.fila.pop("cpu", None)
        elif carga >= nucleos and self.cpu_melhorou:
            agora = self.relogio()
            if self.cpu_hora is None or agora - self.cpu_hora >= ESPERA_CPU:
                self.cpu_melhorou, self.cpu_hora = False, agora
                self._novo("cpu", "Processador no limite", _texto_carga(carga, nucleos))

    def atualizar(self, leitura):
        """Aplica uma leitura de ler(). Retorna True se o aviso atual mudou."""
        antes = self.mensagem()
        self._bateria(leitura.get("bateria"), leitura.get("tomada"))
        self._disco(leitura.get("disco"))
        self._processador(leitura.get("carga"), leitura.get("nucleos"))
        return self.mensagem() != antes

    def dispensar(self, n):
        """Fecha o aviso atual se for o n. Um toque atrasado nao fecha o seguinte."""
        for regra, aviso in self.fila.items():
            if aviso["n"] != n:
                return False
            del self.fila[regra]
            return True
        return False

    def mensagem(self):
        for aviso in self.fila.values():
            return dict(aviso)
        return {"n": 0}
