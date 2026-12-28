"""Bateria, disco e carga deste Mac. Nada sai do computador, a nao ser para a placa."""
import json
import os
import re
import shutil
import subprocess


def bateria():
    texto = subprocess.run(["/usr/bin/pmset", "-g", "batt"], stdout=subprocess.PIPE).stdout.decode()
    achado = re.search(r"(\d+)%; ([^;]+);", texto)
    if not achado:
        return {"t": "linha", "r": "Bateria", "v": "sem"}
    p = int(achado.group(1))
    # "discharging" contem "charging", por isso a comparacao exata
    sinal = "+" if achado.group(2) in ("charging", "charged", "finishing charge") else ""
    return {"t": "barra", "r": "Bateria", "v": "%d%%%s" % (p, sinal), "p": p, "cor": "vermelho" if p <= 20 else ""}


def ligado():
    texto = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"], stdout=subprocess.PIPE).stdout.decode()
    import time
    horas = int(time.time() - int(re.search(r"sec = (\d+)", texto).group(1))) // 3600
    return "%dd %dh" % (horas // 24, horas % 24)


disco = shutil.disk_usage(os.path.expanduser("~"))
usado = 100 - disco.free * 100 // disco.total
carga, nucleos = os.getloadavg()[0], os.cpu_count()
print(json.dumps({"telas": [[
    {"t": "titulo", "v": "Este Mac"},
    bateria(),
    {"t": "barra", "r": "Disco", "v": "%d%%" % usado, "p": usado, "cor": "vermelho" if usado >= 90 else ""},
    {"t": "barra", "r": "Processador", "v": "%.1f/%d" % (carga, nucleos), "p": int(carga * 100 / nucleos)},
    {"t": "linha", "r": "Disco livre", "v": "%d GB" % (disco.free // 10 ** 9)},
    {"t": "linha", "r": "Ligado ha", "v": ligado()},
]]}))
