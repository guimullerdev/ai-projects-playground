// App Claude: uso, projetos, avisos de sessao e pedidos de permissao.
#pragma once
#include "sistema.h"

const int OK_Y = 180;
const int32_t OK_ATRASO_MS = 500;  // evita fechar um alerta que acabou de aparecer
const int N_ABAS = 3, ABA_USO = 0, ABA_PEDIDOS = 2;
const char *ABAS[] = {"USO", "PROJETOS", "APROVAR"};
const int TROCA_X = 220, TROCA_Y = 4, TROCA_W = 96, TROCA_H = 36;  // botao que alterna hoje e semana

JsonDocument dados;
String dadosTexto;
bool temDados = false;
int aba = 0;
bool semana = false;  // o que a aba USO mostra
uint32_t alertaDesenhado = 0;

// Lista de pedidos: cada item responde pelo proprio "r".
const int ITEM_H = 80;
const int NAO_X = 218, SIM_X = 270, ITEM_W = 46;

// Um pedido aberto na tela inteira, para ler o que nao cabe na lista.
const int MAX_LINHAS = 8;
struct Permissao {
  bool ativa = false, aprovar = false, enviada = false;
  String r, pasta, linhas[MAX_LINHAS];
  int nLinhas = 0, tam = 1;
  uint32_t desenhada = 0;
} permissao;
const int BOTAO_Y = 178, BOTAO_W = 100, BOTAO_X[] = {4, 110, 216};

String curto(uint64_t n) {
  if (n >= 1000000000ULL) return String(n / 1e9, 2) + "B";
  if (n >= 1000000ULL) return String(n / 1e6, 1) + "M";
  if (n >= 1000ULL) return String(n / 1e3, 1) + "k";
  return String((uint32_t)n);
}

bool claudeVisivel() {
  return visivel("claude");
}

// Alertas e pedidos abertos usam a tela inteira.
bool claudeCheio() {
  return permissao.ativa || alerta.total;
}

bool coberta() {
  return !claudeVisivel() || claudeCheio();
}

void desenhaIcone(int i, int x, int y, uint16_t cor) {
  if (i == ABA_USO) {  // barras
    gfx->fillRect(x - 11, y + 2, 6, 8, cor);
    gfx->fillRect(x - 3, y - 4, 6, 14, cor);
    gfx->fillRect(x + 5, y - 10, 6, 20, cor);
  } else if (i == ABA_PEDIDOS) {  // visto
    for (int d = 0; d < 5; d++) {
      gfx->drawLine(x - 11, y - 2 + d, x - 4, y + 5 + d, cor);
      gfx->drawLine(x - 4, y + 5 + d, x + 11, y - 10 + d, cor);
    }
  } else {  // pasta
    gfx->fillRect(x - 12, y - 9, 10, 5, cor);
    gfx->fillRect(x - 12, y - 6, 24, 16, cor);
  }
}

void desenhaMenu() {
  gfx->fillRect(0, 0, MENU_W + 2, ALTURA, FUNDO);
  for (int i = 0; i < N_ABAS; i++) {
    int y = i * ABA_H;
    bool chama = i == ABA_PEDIDOS && totalPedidos;
    uint16_t cor = i == aba ? CLARO : TEXTO;
    gfx->fillRect(0, y, MENU_W, ABA_H - 2, i == aba ? LARANJA : chama ? AMARELO : PAINEL);
    if (chama) textoCentro(MENU_W / 2, y + 11, 3, cor, String(min(totalPedidos, 99)));
    else desenhaIcone(i, MENU_W / 2, y + 22, cor);
    textoCentro(MENU_W / 2, y + 44, 1, cor, ABAS[i]);
  }
  desenhaStatus();
}

void desenhaTotais(JsonObject t) {
  uint64_t entrada = t["entrada"], saida = t["saida"], cache = t["cache"];
  titulo(CX, 12, 1, TEXTO, "Hoje");
  titulo(CX, 48, 2, LARANJA, curto(entrada + saida));
  texto(CX, 88, 1, CINZA, "tokens novos (entrada + saida)");
  const char *nomes[] = {"Entrada", "Saida", "Cache lido", "Respostas"};
  String valores[] = {curto(entrada), curto(saida), curto(cache), String(t["respostas"].as<uint32_t>())};
  for (int i = 0; i < 4; i++) {
    int y = 106 + i * 33;
    gfx->drawFastHLine(CX, y, CDIR - CX, PAINEL);
    texto(CX, y + 10, 2, CINZA, nomes[i]);
    textoDireita(CDIR, y + 10, 2, TEXTO, valores[i]);
  }
}

void desenhaSemana() {
  uint64_t entrada = dados["semana"]["entrada"], saida = dados["semana"]["saida"];
  titulo(CX, 12, 1, TEXTO, "7 dias");
  titulo(CX, 48, 2, LARANJA, curto(entrada + saida));
  uint64_t maior = 1;
  for (JsonArray d : dados["dias"].as<JsonArray>()) maior = max(maior, d[1].as<uint64_t>());
  int i = 0;
  for (JsonArray d : dados["dias"].as<JsonArray>()) {
    uint64_t v = d[1];
    int x = CX + i * 36, h = v * 110 / maior;
    if (v && h < 2) h = 2;
    String rotulo = v >= 100000000ULL && v < 1000000000ULL ? String((uint32_t)(v / 1000000)) + "M" : v ? curto(v) : "-";
    textoCentro(x + 15, 214 - h - 11, 1, CINZA, rotulo);
    gfx->fillRect(x, 214 - h, 30, h, i == 6 ? LARANJA : CINZA);
    textoCentro(x + 15, 220, 2, i == 6 ? LARANJA : TEXTO, d[0].as<const char *>());
    i++;
  }
}

void desenhaUso() {
  if (semana) desenhaSemana();
  else desenhaTotais(dados["hoje"]);
  botao(TROCA_X, TROCA_Y, TROCA_W, TROCA_H, PAINEL, TEXTO, semana ? "HOJE" : "SEMANA");
}

void desenhaProjetos() {
  JsonArray lista = dados["projetos"];
  titulo(CX, 10, 1, TEXTO, "Projetos");
  textoDireita(CDIR, 16, 1, CINZA, "tokens, 7 dias");
  uint64_t maior = lista.size() ? max<uint64_t>(1, lista[0][1].as<uint64_t>()) : 1;
  int y = 38;
  for (JsonArray p : lista) {
    uint64_t v = p[1];
    String nome = p[0].as<const char *>();
    if (nome.length() > 21) nome = nome.substring(0, 20) + "~";
    texto(CX, y, 2, TEXTO, nome);
    gfx->fillRect(CX, y + 21, max(2, (int)(v * 172 / maior)), 8, LARANJA);
    textoDireita(CDIR, y + 18, 2, CINZA, curto(v));
    y += 41;
  }
  if (!lista.size()) texto(CX, 100, 2, CINZA, "Sem uso na semana");
}

void desenhaAlerta() {
  bool espera = alerta.estado == "espera", erro = alerta.estado == "erro";
  uint16_t cor = espera ? LARANJA : erro ? VERMELHO : VERDE;
  gfx->fillScreen(FUNDO);
  gfx->fillRect(0, 0, LARGURA, 48, cor);
  texto(8, 13, 3, CLARO, espera ? "ESPERA VOCE" : erro ? "PAROU: ERRO" : "TERMINOU");
  textoDireita(LARGURA - 8, 17, 2, CLARO, alerta.hora);
  int porLinha = alerta.projeto.length() > 17 ? 17 : alerta.projeto.length();
  texto(8, 80, 3, TEXTO, alerta.projeto.substring(0, porLinha));
  texto(8, 108, 3, TEXTO, alerta.projeto.substring(porLinha));
  texto(8, 144, 2, CINZA, alerta.detalhe.substring(0, 20));
  if (alerta.total > 1) textoDireita(LARGURA - 8, 144, 2, cor, "+" + String(alerta.total - 1));
  botao(8, OK_Y, LARGURA - 16, ALTURA - OK_Y - 8, PAINEL, TEXTO, "OK");
  alertaDesenhado = millis();
}

void desenhaBotao(int i, uint16_t cor, uint16_t corTexto, const char *nome) {
  botao(BOTAO_X[i], BOTAO_Y, BOTAO_W, ALTURA - BOTAO_Y - 4, cor, corTexto, nome);
}

void desenhaPermissao() {
  gfx->fillScreen(FUNDO);
  gfx->fillRect(0, 0, LARGURA, 28, LARANJA);
  texto(8, 7, 2, CLARO, "PERMITIR?");
  if (totalPedidos > 1) textoDireita(LARGURA - 8, 7, 2, CLARO, "+" + String(totalPedidos - 1));
  texto(4, 34, 1, CINZA, permissao.pasta);
  int passo = permissao.tam == 2 ? 24 : 13;
  for (int i = 0; i < permissao.nLinhas; i++) {
    texto(4, 50 + i * passo, permissao.tam, i ? TEXTO : LARANJA, permissao.linhas[i]);
  }
  if (!permissao.aprovar) texto(4, 164, 1, VERMELHO, "Nao da para ler tudo aqui: para aprovar, use o Mac.");
  desenhaBotao(0, VERMELHO, CLARO, "NEGAR");
  desenhaBotao(1, PAINEL, TEXTO, "VOLTAR");
  if (permissao.aprovar) desenhaBotao(2, VERDE, CLARO, "APROVAR");
  permissao.desenhada = millis();
}

void desenhaItem(int i) {
  Item &p = itens[i];
  int y = i * ITEM_H;
  gfx->fillRect(MENU_W + 2, y, LARGURA - MENU_W - 2, ITEM_H, FUNDO);
  if (i >= nItens) return;
  texto(CX - 4, y + 5, 1, LARANJA, p.pasta);
  for (int l = 0; l < ITEM_LINHAS; l++) texto(CX - 4, y + 17 + l * 10, 1, TEXTO, p.linhas[l]);
  if (p.enviado) {
    texto(NAO_X + 7, y + 32, 2, CINZA, "ENVIADO");
  } else {
    botao(NAO_X, y + 4, ITEM_W, ITEM_H - 10, VERMELHO, CLARO, "NAO");
    if (p.aprovar) botao(SIM_X, y + 4, ITEM_W, ITEM_H - 10, VERDE, CLARO, "SIM");
    else botao(SIM_X, y + 4, ITEM_W, ITEM_H - 10, PAINEL, TEXTO, "VER");
  }
  gfx->drawFastHLine(MENU_W + 2, y + ITEM_H - 2, LARGURA, PAINEL);
  p.desenhado = millis();
}

void desenhaPedidos() {
  for (int i = 0; i < nItens; i++) desenhaItem(i);
  if (nItens) return;
  if (!viaRede) return texto(CX, 110, 2, CINZA, "Nenhum pedido agora");
  texto(CX, 100, 2, CINZA, "Sem cabo USB");
  texto(CX, 128, 1, CINZA, "Por Wi-Fi, responda aos pedidos no Mac.");
}

void desenhaCorpo() {
  gfx->fillRect(MENU_W + 2, 0, LARGURA - MENU_W - 2, ALTURA, FUNDO);
  if (aba == ABA_PEDIDOS) {
    desenhaPedidos();
  } else if (!temDados) {
    texto(CX, 100, 2, TEXTO, "Aguardando o Mac...");
    texto(CX, 128, 1, CINZA, "Rode: python3 host/daemon.py");
    const char *avisos[] = {"", "Wi-Fi: entrando na rede...", "Wi-Fi: procurando o Mac...", "Wi-Fi: ligado"};
    texto(CX, 146, 1, CINZA, avisos[rede::estado]);
  } else if (aba == ABA_USO) {
    desenhaUso();
  } else {
    desenhaProjetos();
  }
}

void desenhaClaude() {
  if (permissao.ativa) {
    desenhaPermissao();
  } else if (alerta.total) {
    desenhaAlerta();
  } else {
    desenhaMenu();
    desenhaCorpo();
  }
}

void trocaAba(int nova) {
  if (nova < 0 || nova >= N_ABAS || nova == aba) return;
  aba = nova;
  if (!coberta()) desenhaClaude();
}

void mostraAlerta(const Alerta &novo) {
  bool igual = novo.total == alerta.total && novo.n == alerta.n;
  alerta = novo;
  acendeLed();
  if (!igual && !permissao.ativa && claudeVisivel()) desenhaClaude();
}

void enviaPedido(const char *tipo, const String &r, const char *decisao = nullptr) {
  JsonDocument msg;
  msg["tipo"] = tipo;
  msg["r"] = r;
  if (decisao) msg["d"] = decisao;
  envia(msg);
}

void fechaPermissao() {
  if (!permissao.ativa) return;
  permissao = Permissao();
  if (claudeVisivel()) desenhaClaude();
}

void recebePermissao(JsonDocument &doc) {
  Permissao nova;
  nova.ativa = true;
  nova.r = doc["r"] | "";
  nova.pasta = doc["pasta"] | "";
  nova.tam = doc["tam"] | 1;
  nova.aprovar = doc["aprovar"] | false;
  for (const char *l : doc["linhas"].as<JsonArray>()) {
    if (nova.nLinhas == MAX_LINHAS) {
      nova.aprovar = false;  // nunca aprovar o que nao foi mostrado inteiro
      break;
    }
    nova.linhas[nova.nLinhas++] = l;
  }
  int total = doc["total"] | 1;
  bool igual = permissao.ativa && permissao.r == nova.r && !permissao.enviada && total == totalPedidos;
  totalPedidos = total;
  acendeLed();
  if (igual) return;  // nao redesenha embaixo do dedo
  if (!claudeVisivel()) return enviaPedido("fechar", nova.r);  // chegou depois de sair do app
  permissao = nova;
  desenhaPermissao();
}

void recebePedidos(JsonDocument &doc) {
  int total = doc["total"], n = 0;
  bool mudouTotal = total != totalPedidos, naLista = aba == ABA_PEDIDOS && !coberta();
  bool estavaVazia = !nItens;
  totalPedidos = total;
  bool redesenhar[MAX_ITENS] = {};
  for (JsonObject o : doc["itens"].as<JsonArray>()) {
    if (n == MAX_ITENS) break;
    Item novo;
    novo.r = o["r"] | "";
    novo.pasta = o["pasta"] | "";
    novo.aprovar = o["aprovar"] | false;
    int l = 0;
    for (const char *s : o["linhas"].as<JsonArray>()) {
      if (l == ITEM_LINHAS) {
        novo.aprovar = false;  // nunca aprovar o que nao foi mostrado inteiro
        break;
      }
      novo.linhas[l++] = s;
    }
    // O mesmo pedido no mesmo lugar fica como esta, para nao piscar embaixo do dedo.
    if (n >= nItens || itens[n].r != novo.r || itens[n].enviado) {
      itens[n] = novo;
      itens[n].desenhado = millis();
      redesenhar[n] = true;
    }
    n++;
  }
  for (int i = n; i < nItens; i++) redesenhar[i] = true;
  nItens = n;
  acendeLed();
  if (naLista && (estavaVazia || !n)) desenhaCorpo();
  else if (naLista) for (int i = 0; i < MAX_ITENS; i++) if (redesenhar[i]) desenhaItem(i);
  if (permissao.ativa) fechaPermissao();
  else if (mudouTotal && !coberta()) desenhaMenu();
}

void recebeAlertas(JsonDocument &doc) {
  Alerta novo;
  novo.total = doc["total"];
  novo.n = doc["n"] | 0u;
  novo.estado = doc["estado"] | "";
  novo.projeto = doc["projeto"] | "";
  novo.detalhe = doc["detalhe"] | "";
  novo.hora = doc["hora"] | "";
  mostraAlerta(novo);
}

void recebeUso(JsonDocument &doc) {
  if (doc["agora"].is<int64_t>()) acertaRelogio(doc["agora"], doc["fuso"] | 0);
  conectado = true;
  ultimoDado = millis();
  String novo;
  serializeJson(doc["dados"], novo);
  if (novo == dadosTexto) return;  // so redesenha quando muda, para nao piscar
  dadosTexto = novo;
  dados.set(doc["dados"]);
  temDados = true;
  if (!coberta() && aba != ABA_PEDIDOS) desenhaCorpo();
}

void tocaPermissao(int x, int y, uint32_t inicio) {
  if (permissao.enviada || y < BOTAO_Y || cedoDemais(inicio, permissao.desenhada)) return;
  int i = 0;
  while (i < 3 && (x < BOTAO_X[i] || x >= BOTAO_X[i] + BOTAO_W)) i++;
  if (i == 3 || (i == 2 && !permissao.aprovar)) return;
  permissao.enviada = true;
  if (i == 1) enviaPedido("fechar", permissao.r);  // o daemon responde com a lista
  else enviaPedido("decisao", permissao.r, i ? "allow" : "deny");
  gfx->fillRect(0, BOTAO_Y, LARGURA, ALTURA - BOTAO_Y, FUNDO);
  if (i != 1) texto(LARGURA / 2 - 42, BOTAO_Y + 22, 2, CINZA, "ENVIADO");
}

void tocaLista(int x, int y, uint32_t inicio) {
  int i = y / ITEM_H;
  if (i >= nItens || x < NAO_X) return;
  Item &p = itens[i];
  if (p.enviado || cedoDemais(inicio, p.desenhado)) return;
  if (x < NAO_X + ITEM_W) enviaPedido("decisao", p.r, "deny");
  else if (x < SIM_X) return;  // vao entre os botoes
  else if (p.aprovar) enviaPedido("decisao", p.r, "allow");
  else return enviaPedido("abrir", p.r);
  p.enviado = true;
  desenhaItem(i);
}

void tocaClaude(int x, int y, uint32_t inicio) {
  if (permissao.ativa) {
    tocaPermissao(x, y, inicio);
  } else if (alerta.total) {
    if (y < OK_Y - 10 || (int32_t)(inicio - alertaDesenhado) < OK_ATRASO_MS) return;
    dispensaAlerta(alerta.n);  // o daemon responde com o que mostrar em seguida
  } else if (x < MENU_W + 4) {
    trocaAba(min(N_ABAS - 1, y / ABA_H));
  } else if (aba == ABA_PEDIDOS) {
    tocaLista(x, y, inicio);
  } else if (aba == ABA_USO && temDados && x >= TROCA_X - 8 && y < TROCA_Y + TROCA_H + 6) {
    semana = !semana;
    desenhaCorpo();
  }
}

void fechaClaude() {
  if (!permissao.ativa) return;
  enviaPedido("fechar", permissao.r);
  permissao = Permissao();
}

void claudeSemMac() {
  nItens = totalPedidos = trabalhando = 0;  // sem o daemon, pedidos e alertas podem estar velhos
  alerta = Alerta();
  permissao = Permissao();
  acendeLed();
  if (claudeVisivel()) desenhaClaude();
}
