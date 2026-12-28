// Mostra um app instalado: o Mac manda as telas em blocos prontos, e a placa desenha e guarda a ultima versao.
#pragma once
#include "biblioteca.h"

const int CORPO_H = 232;  // embaixo fica o aviso de dado antigo
const uint32_t REPETE_ABERTO_MS = 15000, GUARDA_MS = 600000;

JsonDocument painel;
String painelTexto, painelErro;
int painelTela = 0;
bool painelMudou = false, painelPedido = false;  // falta gravar; esperando a resposta de um botao
uint32_t painelAviso = 0, painelGravado = 0, painelPronto = 0;

void avisaAberto(const String &id) {
  JsonDocument msg;
  msg["tipo"] = "aberto";
  msg["app"] = id;
  envia(msg);
  painelAviso = millis();
}

uint16_t corDe(const char *nome) {
  String c = nome ? nome : "";
  return c == "verde" ? VERDE : c == "vermelho" ? VERMELHO : c == "laranja" ? LARANJA : c == "cinza" ? CINZA : c == "azul" ? AZUL : TEXTO;
}

int alturaBloco(const String &t) {
  return t == "titulo" ? 30 : t == "texto" ? 22 : t == "numero" ? 46 : t == "linha" ? 26 : t == "barra" ? 42 : t == "grafico" ? 110 : t == "botao" ? 64 : 0;
}

void desenhaGrafico(int y, JsonArray colunas) {
  float maior = 0.001;
  for (JsonArray c : colunas) maior = max(maior, c[1].as<float>());
  int i = 0;
  for (JsonArray c : colunas) {
    if (i == 7) break;
    int x = CX + i * 36, h = constrain((int)(max(0.0f, c[1].as<float>()) * 72 / maior), 1, 72);
    textoCentro(x + 15, y + 84 - h - 10, 1, CINZA, String(c[2] | "").substring(0, 5));
    gfx->fillRect(x, y + 84 - h, 30, h, apps[atual].cor);
    textoCentro(x + 15, y + 90, 1, TEXTO, String(c[0] | "").substring(0, 5));
    i++;
  }
}

void desenhaBloco(int y, JsonObject b) {
  String t = b["t"] | "", v = b["v"] | "", r = b["r"] | "";
  uint16_t cor = corDe(b["cor"]);
  if (t == "titulo") {
    titulo(CX, y + 8, 1, apps[atual].cor, corta(v, 20));
  } else if (t == "texto") {
    texto(CX, y + 4, 2, cor, corta(v, 21));
  } else if (t == "numero") {
    titulo(CX, y + 9, 2, cor, corta(v, 9));
  } else if (t == "linha") {
    gfx->drawFastHLine(CX, y, CDIR - CX, PAINEL);
    v = corta(v, 12);
    texto(CX, y + 6, 2, CINZA, corta(r, max(1, 20 - (int)v.length())));
    textoDireita(CDIR, y + 6, 2, cor, v);
  } else if (t == "barra") {
    v = corta(v, 10);
    texto(CX, y + 4, 2, CINZA, corta(r, max(1, 20 - (int)v.length())));
    textoDireita(CDIR, y + 4, 2, cor, v);
    gfx->fillRect(CX, y + 24, CDIR - CX, 10, PAINEL);
    gfx->fillRect(CX, y + 24, (CDIR - CX) * constrain(b["p"] | 0, 0, 100) / 100, 10, apps[atual].cor);
  } else if (t == "grafico") {
    desenhaGrafico(y, b["v"]);
  } else if (t == "botao") {
    botao(CX, y + 2, CDIR - CX, 60, painelPedido ? PAINEL : apps[atual].cor, painelPedido ? CINZA : CLARO, painelPedido ? "AGUARDE" : v.substring(0, 18).c_str());
  }
}

void desenhaCorpoPainel() {
  gfx->fillRect(MENU_W + 2, 0, LARGURA - MENU_W - 2, ALTURA, FUNDO);
  JsonArray telas = painel["telas"];
  if (!telas.size()) {
    texto(CX, 90, 2, TEXTO, painelErro.length() ? "Sem dados" : "Aguardando o Mac...");
    texto(CX, 118, 1, CINZA, corta(painelErro, 42));
    return;
  }
  int y = 0;
  for (JsonObject b : telas[painelTela].as<JsonArray>()) {
    int h = alturaBloco(b["t"] | "");
    if (!h || y + h > CORPO_H) break;
    desenhaBloco(y, b);
    y += h;
  }
  String hora = painel["quando"] | "--:--";
  if (painelErro.length()) texto(CX, CORPO_H, 1, VERMELHO, corta(hora + " " + painelErro, 42));
  else if (!conectado) texto(CX, CORPO_H, 1, VERMELHO, "Dados de " + hora);
}

void desenhaPainel() {
  int n = painel["telas"].size();
  if (painelTela >= n) painelTela = 0;
  gfx->fillRect(0, 0, MENU_W + 2, ALTURA, FUNDO);
  for (int i = 0; i < 3; i++) {
    gfx->fillRect(0, i * ABA_H, MENU_W, ABA_H - 2, i == 1 ? FUNDO : PAINEL);
  }
  uint16_t cor = n > 1 ? TEXTO : FUNDO;
  gfx->fillTriangle(26, 18, 12, 40, 40, 40, cor);
  gfx->fillTriangle(26, 2 * ABA_H + 42, 12, 2 * ABA_H + 20, 40, 2 * ABA_H + 20, cor);
  if (n > 1) textoCentro(26, ABA_H + 24, 2, TEXTO, String(painelTela + 1) + "/" + n);
  desenhaStatus();
  desenhaCorpoPainel();
}

void guardaPainel() {
  if (!painelMudou || atual < 0) return;
  painelMudou = false;
  painelGravado = max<uint32_t>(1, millis());
  if (discoLivre() >= 8192) gravaArquivo(arquivoDados(apps[atual].id), painelTexto);
}

void abrePainel() {
  painel.clear();
  painelErro = "";
  painelTela = 0;
  painelMudou = painelPedido = false;
  painelGravado = 0;
  painelTexto = leArquivo(arquivoDados(apps[atual].id));
  if (painelTexto.length()) deserializeJson(painel, painelTexto);
  avisaAberto(apps[atual].id);
}

void fechaPainel() {
  guardaPainel();
  painel.clear();
  painelTexto = "";
  avisaAberto("");
}

void passoPainel() {
  static bool antes = false;
  if (antes != conectado) {
    antes = conectado;
    desenhaCorpoPainel();
  }
  if (millis() - painelAviso > REPETE_ABERTO_MS) avisaAberto(apps[atual].id);  // o daemon pode ter reiniciado
  if (painelPedido && millis() - painelPronto > 30000) {
    painelPedido = false;
    desenhaCorpoPainel();
  }
  if (painelMudou && (!painelGravado || millis() - painelGravado > GUARDA_MS)) guardaPainel();
}

const char *recebePainel(JsonDocument &doc) {
  if (vista == INICIO || atual < 0 || !apps[atual].instalado || apps[atual].id != (doc["app"] | "")) return "fechado";
  String erro = doc["erro"] | "", novo;
  bool redesenha = erro != painelErro || painelPedido;
  painelErro = erro;
  painelPedido = false;
  if (!erro.length()) {
    JsonDocument guarda;
    guarda["telas"] = doc["telas"];
    String antes, depois;
    serializeJson(painel["telas"], antes);
    serializeJson(guarda["telas"], depois);
    redesenha |= antes != depois;
    guarda["quando"] = doc["quando"];
    serializeJson(guarda, painelTexto);
    painel = guarda;
    painelMudou = true;
  }
  if (redesenha && vista == NO_APP && podeDesenhar()) desenhaPainel();
  return nullptr;
}

void tocaPainel(int x, int y, uint32_t inicio) {
  JsonArray telas = painel["telas"];
  int n = telas.size();
  if (x < MENU_W + 4) {
    if (n < 2 || (y >= ABA_H && y < 2 * ABA_H)) return;
    painelTela = (painelTela + (y < ABA_H ? n - 1 : 1)) % n;
    return desenhaPainel();
  }
  if (!n || painelPedido || !conectado) return;
  int topo = 0;
  for (JsonObject b : telas[painelTela].as<JsonArray>()) {
    String t = b["t"] | "";
    int h = alturaBloco(t);
    if (t == "botao" && y >= topo && y < topo + h) {
      JsonDocument msg;
      msg["tipo"] = "acao";
      msg["app"] = apps[atual].id;
      msg["acao"] = b["a"] | "";
      msg["n"] = inicio;
      envia(msg);
      painelPedido = true;
      painelPronto = millis();
      return desenhaCorpoPainel();
    }
    topo += h;
  }
}
