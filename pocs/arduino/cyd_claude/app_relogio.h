// App Relogio: hora grande e data. Funciona sem o Mac se a placa ja souber a hora.
#pragma once
#include "sistema.h"

String relogioDesenhado;

void desenhaHoraGrande() {
  relogioDesenhado = horaAtual();
  gfx->fillRect(0, 40, LARGURA, 140, FUNDO);
  tituloCentro(LARGURA / 2, 54, 5, TEXTO, relogioDesenhado);
  if (!temHora()) return textoCentro(LARGURA / 2, 150, 2, CINZA, "Esperando a hora...");
  const char *DIAS[] = {"Domingo", "Segunda", "Terca", "Quarta", "Quinta", "Sexta", "Sabado"};
  const char *MESES[] = {"jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"};
  time_t agora = time(nullptr);
  struct tm t;
  localtime_r(&agora, &t);
  textoCentro(LARGURA / 2, 150, 2, CINZA, String(DIAS[t.tm_wday]) + ", " + t.tm_mday + " " + MESES[t.tm_mon]);
}

void desenhaRelogio() {
  gfx->fillScreen(FUNDO);
  desenhaHoraGrande();
  desenhaStatus();
}

void passoRelogio() {
  if (horaAtual() != relogioDesenhado) desenhaHoraGrande();
}
