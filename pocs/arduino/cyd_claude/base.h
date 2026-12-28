// O que todas as telas usam: tela, cores, textos, botoes, relogio e envio de mensagens.
#pragma once
#include <Arduino_GFX_Library.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <sys/time.h>
#include <time.h>
#include "FreeSansBold10pt7b.h"
#include "rede.h"

#define SISTEMA_VERSAO "1.1"

const int LARGURA = 320, ALTURA = 240;
const int MENU_W = 52, ABA_H = 62, STATUS_Y = 3 * ABA_H;  // menu na lateral; embaixo dele, a hora e a bolinha
const int CX = 62, CDIR = 314;  // limites do conteudo, a direita do menu

#define RGB(c) (uint16_t)(((c) >> 8 & 0xF800) | ((c) >> 5 & 0x07E0) | ((c) >> 3 & 0x001F))
// Paleta do Tailwind CSS v3, com tons escuros o bastante para ler sobre o branco.
const uint16_t FUNDO = RGB(0xFFFFFF), TEXTO = RGB(0x1C1917), CINZA = RGB(0x57534E), PAINEL = RGB(0xD6D3D1);
const uint16_t LARANJA = RGB(0xC2410C), VERDE = RGB(0x15803D), VERMELHO = RGB(0xB91C1C), AMARELO = RGB(0xFBBF24);
const uint16_t AZUL = RGB(0x1D4ED8);
const uint16_t CLARO = FUNDO;  // texto sobre laranja, verde ou vermelho
const int PONTO_X = MENU_W / 2, PONTO_Y = STATUS_Y + 15;
const int LED_R = 4, LED_G = 16, LED_B = 17;  // acendem em nivel baixo
const int LUZ = 21;
const int32_t BOTAO_ATRASO_MS = 800;  // evita responder a algo que acabou de aparecer

Arduino_DataBus *bus = new Arduino_ESP32SPI(2 /* DC */, 15 /* CS */, 14 /* SCK */, 13 /* MOSI */, 12 /* MISO */, HSPI);
Arduino_GFX *gfx = new Arduino_ILI9341(bus, GFX_NOT_DEFINED /* RST */, 1 /* rotation */, true /* esta tela inverte as cores */);

bool conectado = false;
bool viaRede = false;  // de onde veio a ultima mensagem do Mac
uint32_t ultimoDado = 0;
int trabalhando = 0;  // sessoes do Claude no meio de um turno

void texto(int x, int y, int tam, uint16_t cor, const String &s) {
  gfx->setTextSize(tam);
  gfx->setTextColor(cor);
  gfx->setCursor(x, y);
  gfx->print(s);
}

void textoDireita(int x, int y, int tam, uint16_t cor, const String &s) {
  texto(x - s.length() * 6 * tam, y, tam, cor, s);
}

void textoCentro(int x, int y, int tam, uint16_t cor, const String &s) {
  texto(x - ((int)s.length() * 6 - 1) * tam / 2, y, tam, cor, s);
}

// Letra com contorno suave, para titulos e numeros grandes. y e o topo das letras, com 14 px por tamanho.
void titulo(int x, int y, int tam, uint16_t cor, const String &s) {
  gfx->setFont(&FreeSansBold10pt7b);
  texto(x, y + 14 * tam, tam, cor, s);
  gfx->setFont();
}

void tituloCentro(int x, int y, int tam, uint16_t cor, const String &s) {
  int16_t x1, y1;
  uint16_t w, h;
  gfx->setFont(&FreeSansBold10pt7b);
  gfx->setTextSize(tam);
  gfx->getTextBounds(s.c_str(), 0, 0, &x1, &y1, &w, &h);
  gfx->setFont();
  titulo(x - x1 - w / 2, y, tam, cor, s);
}

void botao(int x, int y, int w, int h, uint16_t cor, uint16_t corTexto, const char *nome) {
  gfx->fillRoundRect(x, y, w, h, 6, cor);
  textoCentro(x + w / 2, y + h / 2 - 7, 2, corTexto, nome);
}

String corta(const String &s, unsigned n) {
  return s.length() > n ? s.substring(0, n - 1) + "~" : s;
}

bool dentro(int x, int y, int bx, int by, int bw, int bh) {
  return x >= bx && x < bx + bw && y >= by && y < by + bh;
}

// O toque precisa comecar depois do atraso: um dedo que ja estava na tela nao vale.
bool cedoDemais(uint32_t inicio, uint32_t desenhado) {
  return (int32_t)(inicio - desenhado) < BOTAO_ATRASO_MS;
}

void led(bool r, bool g, bool b) {
  digitalWrite(LED_R, !r);
  digitalWrite(LED_G, !g);
  digitalWrite(LED_B, !b);
}

void envia(JsonDocument &msg) {
  if (viaRede) {
    String s;
    serializeJson(msg, s);
    return rede::envia(s);
  }
  serializeJson(msg, Serial);
  Serial.println();
}

// Preferencias do sistema; as do Wi-Fi ficam em rede.h.
String leAjuste(const char *nome, const String &padrao) {
  Preferences p;
  if (!p.begin("sistema", true)) return padrao;
  String s = p.getString(nome, padrao);
  p.end();
  return s;
}

void gravaAjuste(const char *nome, const String &valor) {
  if (leAjuste(nome, "\x01") == valor) return;  // poupa a memoria
  Preferences p;
  p.begin("sistema", false);
  p.putString(nome, valor);
  p.end();
}

// Hora: vem do Mac e, por Wi-Fi, tambem da internet (rede.h). Sem nenhum dos dois, fica desconhecida ao ligar.
bool temHora() {
  return time(nullptr) > 1700000000;
}

String formataHora(const char *formato) {
  if (!temHora()) return "--:--";
  time_t agora = time(nullptr);
  struct tm t;
  localtime_r(&agora, &t);
  char s[24];
  strftime(s, sizeof s, formato, &t);
  return s;
}

String horaAtual() {
  return formataHora("%H:%M");
}

void acertaRelogio(int64_t agora, int32_t fuso) {
  char tz[16];
  int minutos = abs(fuso) / 60;
  snprintf(tz, sizeof tz, "MAC%c%d:%02d", fuso < 0 ? '+' : '-', minutos / 60, minutos % 60);  // POSIX usa o sinal trocado
  if (rede::fuso != tz) {
    rede::mudaFuso(tz);
    gravaAjuste("fuso", tz);
  }
  if (llabs(agora - (int64_t)time(nullptr)) > 2) {
    struct timeval tv = {(time_t)agora, 0};
    settimeofday(&tv, nullptr);
  }
}
