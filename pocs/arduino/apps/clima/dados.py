"""Previsao do tempo pelo Open-Meteo (sem chave). So as coordenadas do config.json sao enviadas."""
import json
import os
import urllib.parse
import urllib.request
from datetime import date

TEMPO = {0: "Ceu limpo", 1: "Quase limpo", 2: "Parcial", 3: "Nublado", 45: "Neblina", 48: "Neblina", 51: "Garoa fraca",
         53: "Garoa", 55: "Garoa forte", 61: "Chuva fraca", 63: "Chuva", 65: "Chuva forte", 71: "Neve fraca",
         73: "Neve", 75: "Neve forte", 80: "Pancadas", 81: "Pancadas", 82: "Pancadas fortes", 95: "Trovoada",
         96: "Granizo", 99: "Granizo"}

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"), encoding="utf-8") as arquivo:
    lugar = json.load(arquivo)
consulta = urllib.parse.urlencode({
    "latitude": lugar["latitude"], "longitude": lugar["longitude"], "timezone": "auto", "forecast_days": 7,
    "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code",
    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max"})
with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + consulta, timeout=12) as r:
    d = json.load(r)

agora, dias = d["current"], d["daily"]
letras = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sab", "Dom"]
nomes = [letras[date.fromisoformat(x).weekday()] for x in dias["time"]]
maximas, minimas = dias["temperature_2m_max"], dias["temperature_2m_min"]
chuva = [p or 0 for p in dias["precipitation_probability_max"]]
print(json.dumps({"telas": [
    [{"t": "titulo", "v": lugar["cidade"]},
     {"t": "numero", "v": "%d C" % round(agora["temperature_2m"])},
     {"t": "texto", "v": TEMPO.get(agora["weather_code"], "Tempo variado")},
     {"t": "linha", "r": "Sensacao", "v": "%d C" % round(agora["apparent_temperature"])},
     {"t": "linha", "r": "Umidade", "v": "%d%%" % agora["relative_humidity_2m"]},
     {"t": "linha", "r": "Hoje", "v": "%d a %d C" % (round(minimas[0]), round(maximas[0]))},
     {"t": "linha", "r": "Chuva", "v": "%d%%" % chuva[0]}],
    [{"t": "titulo", "v": "Maximas da semana"},
     {"t": "grafico", "v": [[n, max(0, m), "%dC" % round(m)] for n, m in zip(nomes, maximas)]},
     {"t": "botao", "v": "ATUALIZAR", "a": "atualizar"}],
    [{"t": "titulo", "v": "Chance de chuva"},
     {"t": "grafico", "v": [[n, c, "%d%%" % c] for n, c in zip(nomes, chuva)]}],
]}))
