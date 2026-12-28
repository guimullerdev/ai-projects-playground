// O "sistema": lista de apps, tela inicial, tela Sistema, botao de status e notificacoes.
// So o app aberto desenha e recebe toques. Regras das telas em UI.md.
#pragma once
#include <vector>
#include "base.h"
#include "icones.h"

struct App {
  String id, nome, versao, resumo;
  uint16_t cor = PAINEL;
  const uint8_t *icone = nullptr;
  bool instalado = false, oculto = false;
  void (*desenha)() = nullptr;
  void (*toca)(int x, int y, uint32_t inicio) = nullptr;
  void (*abre)() = nullptr;
  void (*fecha)() = nullptr;
  void (*passo)() = nullptr;
  bool (*cheio)() = nullptr;  // o app esta usando a tela inteira, sem o botao de status
};

enum Vista { INICIO, NO_APP, SISTEMA };

std::vector<App> apps;
Vista vista = INICIO;
int atual = -1;
bool ocupada = false;  // uma atualizacao de firmware tomou a tela

// Avisos do Claude. Ficam aqui porque valem em qualquer tela.
struct Alerta {
  int total = 0;
  uint32_t n = 0;
  String estado, projeto, detalhe, hora;
} alerta;

const int MAX_ITENS = 3, ITEM_LINHAS = 6;
struct Item {
  bool aprovar = false, enviado = false;
  String r, pasta, linhas[ITEM_LINHAS];
  uint32_t desenhado = 0;
} itens[MAX_ITENS];
int nItens = 0, totalPedidos = 0;

void acendeLed() {
  bool espera = totalPedidos || (alerta.total && alerta.estado == "espera");
  bool erro = !espera && alerta.total && alerta.estado == "erro";
  led(espera || erro, espera || (alerta.total && !erro), false);  // amarelo, vermelho ou verde
}

void dispensaAlerta(uint32_t n) {
  JsonDocument msg;
  msg["tipo"] = "dispensar";
  msg["n"] = n;
  envia(msg);
}

struct Janela {
  String mostra;  // o que esta na tela; vazia se nao ha notificacao
  bool pedido = false;
  uint32_t desenhada = 0;
  uint32_t alertaVisto = 0;
  std::vector<String> vistos;  // pedidos em que o usuario tocou em DEPOIS
  int totalVisto = 0;
} janela;

int achaApp(const String &id) {
  for (size_t i = 0; i < apps.size(); i++) if (apps[i].id == id) return i;
  return -1;
}

bool podeDesenhar() {
  return !ocupada && !janela.mostra.length();
}

bool visivel(const char *id) {
  return vista == NO_APP && podeDesenhar() && atual >= 0 && apps[atual].id == id;
}

bool statusVisivel() {
  return vista == NO_APP && podeDesenhar() && atual >= 0 && !(apps[atual].cheio && apps[atual].cheio());
}

const char *meio() {
  return !conectado ? "sem Mac" : viaRede ? "Wi-Fi" : "USB";
}

void desenhaStatus() {
  gfx->fillRect(0, STATUS_Y, MENU_W, ALTURA - STATUS_Y, PAINEL);
  gfx->drawRect(0, STATUS_Y, MENU_W, ALTURA - STATUS_Y, CINZA);  // parece um botao: abre a tela Sistema
  gfx->fillCircle(PONTO_X, PONTO_Y, trabalhando ? 4 : 5, conectado ? VERDE : VERMELHO);
  textoCentro(PONTO_X, STATUS_Y + 32, 1, TEXTO, horaAtual());
  if (trabalhando) textoCentro(PONTO_X, STATUS_Y + 43, 1, LARANJA, String(min(trabalhando, 9)) + (trabalhando == 1 ? " ativo" : " ativos"));
}

// Um passo do "loading": pontos girando em volta da bolinha enquanto algum agente trabalha.
void giraLoading() {
  static uint32_t ultimo = 0;
  static int passo = 0;
  if (!trabalhando || !statusVisivel() || millis() - ultimo < 120) return;
  ultimo = millis();
  passo = (passo + 1) % 8;
  const int8_t DX[] = {0, 7, 10, 7, 0, -7, -10, -7}, DY[] = {-10, -7, 0, 7, 10, 7, 0, -7};
  const uint16_t RASTRO[] = {LARANJA, LARANJA, CINZA, PAINEL};
  for (int i = 0; i < 4; i++) {
    int p = (passo - i + 8) % 8;
    gfx->fillCircle(PONTO_X + DX[p], PONTO_Y + DY[p], 2, RASTRO[i]);
  }
}

// ---- Inicio ----

const int BARRA_H = 30, BLOCO_W = 98, BLOCO_H = 96, POR_PAGINA = 6;
int paginaInicio = 0;

std::vector<int> naTelaInicial() {
  std::vector<int> v;
  for (size_t i = 0; i < apps.size(); i++) if (!apps[i].oculto) v.push_back(i);
  return v;
}

int blocoX(int i) { return 6 + (i % 3) * 105; }
int blocoY(int i) { return BARRA_H + 6 + (i / 3) * 102; }

void desenhaBarra() {
  gfx->fillRect(0, 0, LARGURA, BARRA_H, PAINEL);
  texto(10, 8, 2, TEXTO, horaAtual());
  String m = meio();
  textoDireita(310, 8, 2, TEXTO, m);
  gfx->fillCircle(310 - m.length() * 12 - 12, 15, 5, conectado ? VERDE : VERMELHO);
}

void desenhaInicio() {
  gfx->fillScreen(FUNDO);
  desenhaBarra();
  std::vector<int> v = naTelaInicial();
  bool mais = v.size() > POR_PAGINA;
  int cabem = mais ? POR_PAGINA - 1 : POR_PAGINA;
  if (paginaInicio * cabem >= (int)v.size()) paginaInicio = 0;
  for (int i = 0; i < cabem && paginaInicio * cabem + i < (int)v.size(); i++) {
    App &a = apps[v[paginaInicio * cabem + i]];
    int x = blocoX(i), y = blocoY(i);
    gfx->fillRoundRect(x, y, BLOCO_W, BLOCO_H, 8, a.cor);
    if (a.icone) gfx->drawBitmap(x + (BLOCO_W - 48) / 2, y + 12, a.icone, 48, 48, CLARO);
    textoCentro(x + BLOCO_W / 2, y + 71, 2, CLARO, a.nome);
    if (a.id == "claude" && totalPedidos) {
      gfx->fillCircle(x + BLOCO_W - 15, y + 15, 13, AMARELO);
      textoCentro(x + BLOCO_W - 14, y + 8, 2, TEXTO, String(min(totalPedidos, 9)));
    }
  }
  if (mais) botao(blocoX(5), blocoY(5), BLOCO_W, BLOCO_H, PAINEL, TEXTO, "MAIS");
}

// ---- Troca de telas ----

void desenhaSistema();

void desenhaTudo() {
  if (ocupada) return;
  if (vista == INICIO) desenhaInicio();
  else if (vista == SISTEMA) desenhaSistema();
  else apps[atual].desenha();
}

void sai() {
  if (vista != INICIO && atual >= 0 && apps[atual].fecha) apps[atual].fecha();
}

void vaiInicio() {
  sai();
  vista = INICIO;
  gravaAjuste("app", "");
  desenhaTudo();
}

void abreApp(int i) {
  if (i < 0 || i >= (int)apps.size()) return vaiInicio();
  if (vista == INICIO || i != atual) {
    sai();
    atual = i;
    if (apps[i].abre) apps[i].abre();
  }
  vista = NO_APP;
  gravaAjuste("app", apps[i].id);
  desenhaTudo();
}

// ---- Sistema ----

void desenhaSistema() {
  App &a = apps[atual];
  gfx->fillScreen(FUNDO);
  gfx->fillRect(0, 0, LARGURA, 34, a.cor);
  titulo(10, 9, 1, CLARO, a.nome);
  textoDireita(310, 10, 2, CLARO, "v" + a.versao);
  for (int i = 0; i < 2; i++) texto(10, 44 + i * 18, 2, TEXTO, a.resumo.substring(i * 25, (i + 1) * 25));
  gfx->drawFastHLine(10, 84, 300, PAINEL);
  texto(10, 92, 2, CINZA, "Conexao");
  textoDireita(310, 92, 2, TEXTO, meio());
  texto(10, 114, 2, CINZA, "Ultimo dado");
  uint32_t s = (millis() - ultimoDado) / 1000;
  textoDireita(310, 114, 2, TEXTO, !ultimoDado ? String("nenhum") : s < 120 ? "ha " + String(s) + " s" : "ha " + String(s / 60) + " min");
  texto(10, 136, 2, CINZA, "Sistema");
  textoDireita(310, 136, 2, TEXTO, SISTEMA_VERSAO);
  botao(8, 164, 148, 68, PAINEL, TEXTO, "VOLTAR");
  botao(164, 164, 148, 68, LARANJA, CLARO, "INICIO");
}

// ---- Notificacoes ----

bool pedidoNovo() {
  if (!totalPedidos) return false;
  if (totalPedidos > janela.totalVisto) return true;
  for (int i = 0; i < nItens; i++) {
    bool visto = false;
    for (String &r : janela.vistos) visto |= r == itens[i].r;
    if (!visto) return true;
  }
  return false;
}

void marcaVistos() {
  janela.vistos.clear();
  for (int i = 0; i < nItens; i++) janela.vistos.push_back(itens[i].r);
  janela.totalVisto = totalPedidos;
}

void desenhaJanela() {
  bool espera = janela.pedido || alerta.estado == "espera", erro = !espera && alerta.estado == "erro";
  uint16_t cor = espera ? AMARELO : erro ? VERMELHO : VERDE;
  gfx->fillRoundRect(9, 53, 302, 178, 12, CINZA);
  gfx->fillRoundRect(12, 56, 296, 172, 10, FUNDO);
  gfx->fillRoundRect(12, 56, 296, 36, 10, cor);
  gfx->fillRect(12, 76, 296, 16, cor);
  texto(22, 67, 2, espera ? TEXTO : CLARO, janela.pedido ? "Claude pede aprovacao" : espera ? "Responda no Mac" : erro ? "Parou: erro" : "Terminou");
  String de = janela.pedido ? itens[0].pasta : alerta.projeto;
  if (janela.pedido) de = de.substring(de.lastIndexOf('/') + 1);
  texto(22, 102, 2, TEXTO, corta(de, 22));
  int total = janela.pedido ? totalPedidos : alerta.total;
  texto(22, 126, 2, CINZA, janela.pedido ? String(total) + (total == 1 ? " pedido" : " pedidos") : total > 1 ? "+" + String(total - 1) + " aviso(s)" : corta(alerta.detalhe, 22));
  botao(22, 156, 132, 62, PAINEL, TEXTO, espera ? "DEPOIS" : "OK");
  botao(166, 156, 132, 62, LARANJA, CLARO, "ABRIR");
  janela.desenhada = millis();
}

// Decide se ha algo novo a mostrar por cima do app aberto.
void passoJanela() {
  if (ocupada) return;
  janela.totalVisto = min(janela.totalVisto, totalPedidos);
  String quer;
  bool pedido = false;
  if (vista == NO_APP && atual >= 0 && apps[atual].id == "claude") {
    marcaVistos();  // o proprio app mostra
    janela.alertaVisto = alerta.total ? alerta.n : 0;
  } else if (pedidoNovo()) {
    pedido = true;
    quer = "p" + String(totalPedidos) + (nItens ? itens[0].r : "");
  } else if (alerta.total && alerta.n != janela.alertaVisto) {
    quer = "a" + String(alerta.n) + "/" + String(alerta.total);
  }
  if (quer == janela.mostra) return;
  janela.mostra = quer;
  janela.pedido = pedido;
  if (quer.length()) desenhaJanela();
  else desenhaTudo();
}

void abreClaude(bool pedidos);

void tocaJanela(int x, int y, uint32_t inicio) {
  if (cedoDemais(inicio, janela.desenhada) || y < 150 || y > 226) return;
  bool abrir = x >= 160, espera = janela.pedido || alerta.estado == "espera", pedido = janela.pedido;
  if (pedido) {
    marcaVistos();
  } else {
    janela.alertaVisto = alerta.n;
    if (!espera) {
      dispensaAlerta(alerta.n);
      alerta = Alerta();
      acendeLed();
    }
  }
  janela.mostra = "";
  if (abrir) abreClaude(pedido);
  else desenhaTudo();
}

// ---- Laco ----

void tocaSistema(int x, int y, uint32_t inicio) {
  if (janela.mostra.length()) return tocaJanela(x, y, inicio);
  if (vista == INICIO) {
    if (y < BARRA_H) return;
    int i = min(1, (y - BARRA_H) / 105) * 3 + min(2, x / 107);
    std::vector<int> v = naTelaInicial();
    bool mais = v.size() > POR_PAGINA;
    if (mais && i == POR_PAGINA - 1) {
      paginaInicio++;
      return desenhaInicio();
    }
    int n = paginaInicio * (mais ? POR_PAGINA - 1 : POR_PAGINA) + i;
    if (n < (int)v.size()) abreApp(v[n]);
  } else if (vista == SISTEMA) {
    if (y < 156) return;
    if (x >= LARGURA / 2) return vaiInicio();
    vista = NO_APP;
    desenhaTudo();
  } else if (x < MENU_W + 4 && y >= STATUS_Y && statusVisivel()) {
    vista = SISTEMA;
    desenhaTudo();
  } else {
    apps[atual].toca(x, y, inicio);
  }
}

// Redesenha hora, conexao e contador so quando mudam.
void passoSistema() {
  giraLoading();
  static uint32_t ultimo = 0;
  if (millis() - ultimo < 50) return;
  ultimo = millis();
  passoJanela();
  static String antes;
  static int pedidosAntes = 0;
  String agora = horaAtual() + meio() + String(trabalhando);
  if (podeDesenhar()) {
    if (vista == INICIO && pedidosAntes != totalPedidos) desenhaInicio();
    pedidosAntes = totalPedidos;
    if (agora != antes) {
      if (vista == INICIO) desenhaBarra();
      else if (statusVisivel()) desenhaStatus();
      antes = agora;
    }
    if (vista == NO_APP && apps[atual].passo) apps[atual].passo();
  }
}
