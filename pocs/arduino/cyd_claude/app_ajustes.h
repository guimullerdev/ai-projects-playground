// App Ajustes: brilho, informacoes e a tela Aplicativos, que oculta e remove apps.
#pragma once
#include "biblioteca.h"

const int NIVEIS[] = {20, 60, 130, 255};
int brilho = 3;
bool naBiblioteca = false, confirmaRemover = false;
int appBiblioteca = 0;
uint32_t ajustesDesenhado = 0;

void aplicaBrilho() {
  ledcWrite(LUZ, NIVEIS[brilho]);
}

void iniciaBrilho() {
  brilho = constrain((int)leAjuste("brilho", "3").toInt(), 0, 3);
  ledcAttach(LUZ, 5000, 8);
  aplicaBrilho();
}

String kb(size_t n) { return String((unsigned)(n / 1024)) + " KB"; }

void desenhaBiblioteca() {
  if (appBiblioteca >= (int)apps.size()) appBiblioteca = 0;  // o Mac pode ter removido um app
  App &a = apps[appBiblioteca];
  gfx->fillRect(MENU_W + 2, 0, LARGURA, ALTURA, FUNDO);
  titulo(CX, 8, 1, TEXTO, a.nome);
  textoDireita(CDIR, 10, 2, CINZA, String(appBiblioteca + 1) + "/" + apps.size());
  texto(CX, 36, 2, CINZA, "Versao " + a.versao);
  texto(CX, 58, 2, CINZA, a.instalado ? "Instalado" : "Integrado");
  bool fixo = a.id == "claude" || a.id == "ajustes";  // sem eles nao haveria avisos nem como mostrar os outros
  texto(CX, 80, 2, a.oculto ? LARANJA : CINZA, fixo ? "Fixo no Inicio" : a.oculto ? "Fora do Inicio" : "Aparece no Inicio");
  botao(62, 106, 122, 62, PAINEL, TEXTO, "ANTERIOR");
  botao(192, 106, 122, 62, PAINEL, TEXTO, "PROXIMO");
  if (!fixo) botao(62, 174, 122, 62, PAINEL, TEXTO, a.oculto ? "MOSTRAR" : "OCULTAR");
  if (a.instalado) botao(192, 174, 122, 62, VERMELHO, CLARO, confirmaRemover ? "CERTEZA?" : "REMOVER");
}

void desenhaAjustes() {
  gfx->fillScreen(FUNDO);
  desenhaStatus();
  ajustesDesenhado = millis();
  if (naBiblioteca) {
    gfx->fillRect(0, 0, MENU_W, ABA_H - 2, PAINEL);
    gfx->fillTriangle(12, 30, 36, 16, 36, 44, TEXTO);
    return desenhaBiblioteca();
  }
  titulo(CX, 8, 1, TEXTO, "Brilho");
  botao(62, 34, 90, 62, PAINEL, TEXTO, "-");
  tituloCentro(188, 50, 2, LARANJA, String(brilho + 1));
  botao(224, 34, 90, 62, PAINEL, TEXTO, "+");
  botao(62, 104, 252, 62, LARANJA, CLARO, "APLICATIVOS");
  const char *rotulos[] = {"Sistema", "Apps: livre", "Memoria"};
  String valores[] = {SISTEMA_VERSAO, kb(discoLivre()), kb(ESP.getFreeHeap())};
  for (int i = 0; i < 3; i++) {
    texto(CX, 176 + i * 21, 2, CINZA, rotulos[i]);
    textoDireita(CDIR, 176 + i * 21, 2, TEXTO, valores[i]);
  }
}

void abreAjustes() {
  naBiblioteca = confirmaRemover = false;
}

void tocaAjustes(int x, int y, uint32_t inicio) {
  if (!naBiblioteca) {
    if (y >= 30 && y < 100 && (x < 156 || x >= 220) && x > MENU_W) {
      brilho = constrain(brilho + (x < 156 ? -1 : 1), 0, 3);
      aplicaBrilho();
      gravaAjuste("brilho", String(brilho));
      gfx->fillRect(156, 34, 64, 62, FUNDO);
      tituloCentro(188, 50, 2, LARANJA, String(brilho + 1));
    } else if (y >= 100 && y < 170 && x > MENU_W) {
      naBiblioteca = true;
      appBiblioteca = 0;
      desenhaAjustes();
    }
    return;
  }
  if (x < MENU_W + 4) {
    if (y >= ABA_H) return;
    abreAjustes();
    return desenhaAjustes();
  }
  if (appBiblioteca >= (int)apps.size()) return desenhaBiblioteca();
  bool direita = x >= 188, confirmava = confirmaRemover;
  App &a = apps[appBiblioteca];
  confirmaRemover = false;
  if (y >= 102 && y < 171) {
    int n = apps.size();
    appBiblioteca = (appBiblioteca + (direita ? 1 : n - 1)) % n;
  } else if (y >= 171 && !direita && a.id != "claude" && a.id != "ajustes") {
    ocultaApp(appBiblioteca, !a.oculto);
  } else if (y >= 171 && direita && a.instalado) {
    if (confirmava && !cedoDemais(inicio, ajustesDesenhado)) {
      removeApp(String(a.id));
      appBiblioteca = 0;
    } else {
      confirmaRemover = true;
      ajustesDesenhado = millis();
    }
  }
  desenhaBiblioteca();
}
