// Conexao com o Mac por Wi-Fi, usada quando nao chega nada pelo cabo USB.
// Roda em uma tarefa propria, porque conectar pode demorar segundos: a tela e o toque ficam no loop().
// A configuracao chega so pelo USB (host/configurar_wifi.py) e fica gravada na placa.
#pragma once
#include <ArduinoJson.h>
#include <ESPmDNS.h>
#include <NetworkClientSecure.h>
#include <Preferences.h>
#include <WiFi.h>
#include <esp_sntp.h>
#include <time.h>

namespace rede {

enum Estado { DESLIGADO, SEM_WIFI, SEM_MAC, LIGADO };
const char *const NOMES[] = {"desligado", "sem_wifi", "sem_mac", "ligado"};
const char *const NOME_CERT = "cyd-claude";  // o mesmo de host/rede.py
const size_t MENSAGEM_MAX = 2048;
const uint32_t USB_MS = 40000;       // sem mensagens pelo cabo por esse tempo, usa o Wi-Fi
const uint32_t INICIO_MS = 10000;    // ao ligar, da essa chance ao cabo
const uint32_t SILENCIO_MS = 45000;  // o Mac manda algo a cada 15 s; sem isso, a conexao morreu
const uint32_t TENTAR_MS = 5000, TENTAR_WIFI_MS = 20000;

struct Config {
  String ssid, senha, host, ip, chave, cert;
  uint16_t porta = 0;
};

volatile Estado estado = DESLIGADO;
volatile uint32_t ultimoUsb = 0;
volatile bool semPausa = false;  // radio sempre ligado, para receber um firmware
String fuso;                     // so o loop() usa
QueueHandle_t recebidas, aEnviar, novas;  // String*, String* e Config*

// Tudo daqui ate tarefa() so e usado pela tarefa da rede.
Config cfg;
NetworkClientSecure cliente;

void carrega() {
  Preferences p;
  if (!p.begin("wifi", true)) return;  // nunca configurado
  cfg.ssid = p.getString("ssid", "");
  cfg.senha = p.getString("senha", "");
  cfg.host = p.getString("host", "");
  cfg.ip = p.getString("ip", "");
  cfg.chave = p.getString("chave", "");
  cfg.cert = p.getString("cert", "");
  cfg.porta = p.getUShort("porta", 0);
  p.end();
}

void salva() {
  Preferences p;
  p.begin("wifi", false);
  p.clear();
  if (cfg.ssid.length()) {
    p.putString("ssid", cfg.ssid);
    p.putString("senha", cfg.senha);
    p.putString("host", cfg.host);
    p.putString("ip", cfg.ip);
    p.putString("chave", cfg.chave);
    p.putString("cert", cfg.cert);
    p.putUShort("porta", cfg.porta);
  }
  p.end();
}

bool usbAtivo() {
  uint32_t u = ultimoUsb;
  return u ? millis() - u < USB_MS : millis() < INICIO_MS;
}

void esvazia(QueueHandle_t fila) {
  String *s;
  while (xQueueReceive(fila, &s, 0)) delete s;
}

bool conectaEm(IPAddress ip) {
  // O nome e conferido com o do certificado, e o certificado precisa ser o gravado pelo cabo.
  return cliente.connect(ip, cfg.porta, NOME_CERT, cfg.cert.c_str(), nullptr, nullptr);
}

bool conecta() {
  static bool mdns = false;
  if (!mdns) mdns = MDNS.begin("cyd-claude");
  IPAddress ip, reserva;
  if (mdns) ip = MDNS.queryHost(cfg.host);
  bool ok = ip != IPAddress() && conectaEm(ip);
  if (!ok && reserva.fromString(cfg.ip) && reserva != ip) ok = conectaEm(reserva);
  if (!ok) return false;
  JsonDocument ola;
  ola["tipo"] = "ola";
  ola["chave"] = cfg.chave;
  String linha;
  serializeJson(ola, linha);
  linha += '\n';
  esvazia(aEnviar);  // toques feitos sem conexao ja nao valem
  return cliente.write((const uint8_t *)linha.c_str(), linha.length()) == linha.length();
}

void entrega(const String &linha) {
  String *copia = new String(linha);
  if (!xQueueSend(recebidas, &copia, pdMS_TO_TICKS(1000))) delete copia;  // o Mac envia de novo
}

void tarefa(void *) {
  carrega();
  bool iniciado = false, ligado = false, descartar = false;
  uint32_t tentativa = 0, tentativaWifi = 0, ultimaLinha = 0;
  String linha;
  auto desliga = [&] {
    if (ligado) cliente.stop();
    ligado = false;
  };
  for (;;) {
    Config *nova;
    if (xQueueReceive(novas, &nova, 0)) {
      desliga();
      if (iniciado) WiFi.disconnect(true);
      iniciado = false;
      cfg = *nova;
      delete nova;
      salva();
      tentativa = 0;
    }
    if (!cfg.ssid.length()) {
      estado = DESLIGADO;
      delay(200);
      continue;
    }
    if (!iniciado || (WiFi.status() != WL_CONNECTED && millis() - tentativaWifi > TENTAR_WIFI_MS)) {
      desliga();
      if (iniciado) WiFi.disconnect();
      WiFi.persistent(false);  // a senha ja fica nas nossas preferencias
      WiFi.mode(WIFI_STA);
      WiFi.begin(cfg.ssid.c_str(), cfg.senha.length() ? cfg.senha.c_str() : nullptr);
      iniciado = true;
      tentativaWifi = millis();
    }
    if (WiFi.status() != WL_CONNECTED) {
      desliga();
      estado = SEM_WIFI;
      delay(200);
      continue;
    }
    tentativaWifi = millis();
    if (!esp_sntp_enabled()) {  // hora certa mesmo sem o Mac; o fuso e o que o Mac informou
      esp_sntp_setoperatingmode(ESP_SNTP_OPMODE_POLL);
      esp_sntp_setservername(0, "pool.ntp.org");
      esp_sntp_init();
    }
    static bool acordado = false;
    if (acordado != semPausa) {
      acordado = semPausa;
      WiFi.setSleep(!acordado);
    }
    if (usbAtivo()) {
      desliga();
      estado = SEM_MAC;
      delay(200);
      continue;
    }
    if (!ligado) {
      estado = SEM_MAC;
      if (tentativa && millis() - tentativa < TENTAR_MS) {
        delay(100);
        continue;
      }
      ligado = conecta();
      if (!ligado) cliente.stop();
      tentativa = millis();
      ultimaLinha = millis();
      linha = "";
      descartar = false;
      continue;
    }
    uint8_t bloco[256];
    int n;
    while (cliente.available() > 0 && (n = cliente.read(bloco, sizeof bloco)) > 0) {
      for (int i = 0; i < n; i++) {
        char c = bloco[i];
        if (c == '\n') {
          if (!descartar && linha.length()) {
            estado = LIGADO;  // so depois que o Mac aceitou a chave e respondeu
            ultimaLinha = millis();
            entrega(linha);
          }
          linha = "";
          descartar = false;
        } else if (linha.length() >= MENSAGEM_MAX) {
          descartar = true;
        } else {
          linha += c;
        }
      }
    }
    String *s;
    bool ok = true;
    while (ok && xQueueReceive(aEnviar, &s, 0)) {
      ok = cliente.write((const uint8_t *)s->c_str(), s->length()) == s->length();
      delete s;
    }
    if (!ok || !cliente.connected() || millis() - ultimaLinha > SILENCIO_MS) {
      desliga();
      tentativa = millis();
    }
    delay(10);
  }
}

void inicia() {
  recebidas = xQueueCreate(8, sizeof(String *));
  aEnviar = xQueueCreate(16, sizeof(String *));
  novas = xQueueCreate(1, sizeof(Config *));
  cliente.setHandshakeTimeout(8);
  xTaskCreatePinnedToCore(tarefa, "rede", 12288, nullptr, 1, nullptr, 0);  // o loop() roda no nucleo 1
}

// As funcoes abaixo sao chamadas pelo loop().

void mudaFuso(const String &tz) {
  fuso = tz;
  setenv("TZ", tz.c_str(), 1);
  tzset();
}

bool configura(JsonDocument &doc) {
  Config *c = new Config;
  c->ssid = doc["ssid"] | "";
  c->senha = doc["senha"] | "";
  c->host = doc["host"] | "";
  c->ip = doc["ip"] | "";
  c->porta = doc["porta"] | 0;
  c->chave = doc["chave"] | "";
  c->cert = doc["cert"] | "";
  bool completa = !c->ssid.length() || (c->porta && c->chave.length() && c->cert.length());
  if (completa && xQueueSend(novas, &c, pdMS_TO_TICKS(500))) {
    ultimoUsb = 0;  // libera o Wi-Fi ja, para o Mac conferir a conexao
    return true;
  }
  delete c;
  return false;
}

void envia(const String &linha) {
  String *copia = new String(linha + "\n");
  if (!xQueueSend(aEnviar, &copia, 0)) delete copia;
}

String *proxima() {
  String *s = nullptr;
  return xQueueReceive(recebidas, &s, 0) ? s : nullptr;
}

}  // namespace rede
