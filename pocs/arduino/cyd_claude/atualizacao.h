// Troca do firmware pela conexao com o Mac. So comeca depois de um toque na placa.
// O codigo novo vai para a area livre e so passa a valer depois de conferido. Se ele nao falar com o Mac
// em 3 minutos, ou se travar ao ligar, a placa volta ao anterior.
#pragma once
#include <Update.h>
#include <esp_ota_ops.h>
#include <mbedtls/base64.h>
#include <mbedtls/sha256.h>
#include "sistema.h"

// O Arduino confirmaria o firmware novo sozinho, antes do setup(). Aqui quem confirma e confirmaFirmware().
extern "C" bool verifyRollbackLater() {
  return true;
}

namespace ota {

enum Estado { NADA, PERGUNTA, RECEBENDO, PRONTO };
Estado estado = NADA;
size_t tamanho = 0, recebido = 0;
String sha, versao;
uint32_t ultimo = 0, desenhado = 0;
volatile bool provisorio = false;
mbedtls_sha256_context soma;

void vigia(void *) {
  delay(180000);
  if (provisorio) esp_ota_mark_app_invalid_rollback_and_reboot();
  vTaskDelete(nullptr);
}

void inicia() {
  esp_ota_img_states_t s;
  if (esp_ota_get_state_partition(esp_ota_get_running_partition(), &s) == ESP_OK && s == ESP_OTA_IMG_PENDING_VERIFY) {
    provisorio = true;
    xTaskCreate(vigia, "vigia", 3072, nullptr, 2, nullptr);  // separada do loop(), que pode ser o que travou
  }
}

void confirmaFirmware() {
  if (!provisorio) return;
  provisorio = false;
  esp_ota_mark_app_valid_cancel_rollback();
}

void fecha() {
  if (estado == RECEBENDO) {
    Update.abort();
    mbedtls_sha256_free(&soma);
  }
  estado = NADA;
  rede::semPausa = false;
  ocupada = false;
  janela.mostra = "";
  desenhaTudo();
}

void progresso() {
  static int antes = -1;
  int p = tamanho ? (uint64_t)recebido * 100 / tamanho : 0;
  if (p == antes) return;
  antes = p;
  gfx->fillRect(20, 120, 280 * p / 100, 24, LARANJA);
  gfx->fillRect(120, 156, 80, 16, FUNDO);
  textoCentro(160, 156, 2, TEXTO, String(p) + "%");
}

const char *pergunta(JsonDocument &doc) {
  if (estado != NADA) return "ocupado";
  tamanho = doc["tam"] | 0;
  sha = doc["sha"] | "";
  versao = doc["versao"] | "";
  const esp_partition_t *livre = esp_ota_get_next_update_partition(nullptr);
  if (!livre || !tamanho || sha.length() != 64) return "formato";
  if (tamanho > livre->size) return "tamanho";
  estado = PERGUNTA;
  ocupada = true;
  ultimo = desenhado = millis();
  gfx->fillScreen(FUNDO);
  gfx->fillRect(0, 0, LARGURA, 34, LARANJA);
  texto(10, 10, 2, CLARO, "Atualizar o sistema?");
  texto(10, 56, 2, CINZA, "Versao atual");
  textoDireita(310, 56, 2, TEXTO, SISTEMA_VERSAO);
  texto(10, 82, 2, CINZA, "Versao nova");
  textoDireita(310, 82, 2, TEXTO, corta(versao, 10));
  texto(10, 116, 1, CINZA, "Leva alguns minutos. Nao desligue a placa.");
  texto(10, 130, 1, CINZA, "Se der errado, ela volta para a versao atual.");
  botao(8, 164, 148, 68, PAINEL, TEXTO, "AGORA NAO");
  botao(164, 164, 148, 68, LARANJA, CLARO, "ATUALIZAR");
  return nullptr;
}

void toca(int x, int y, uint32_t inicio) {
  if (estado != PERGUNTA || y < 156 || cedoDemais(inicio, desenhado)) return;
  bool sim = x >= LARGURA / 2;
  if (sim && !Update.begin(tamanho)) sim = false;
  JsonDocument msg;
  msg["tipo"] = "ota";
  msg["aceita"] = sim;
  envia(msg);
  if (!sim) return fecha();
  mbedtls_sha256_init(&soma);
  mbedtls_sha256_starts(&soma, 0);
  recebido = 0;
  estado = RECEBENDO;
  ultimo = millis();
  rede::semPausa = true;
  gfx->fillScreen(FUNDO);
  tituloCentro(160, 70, 1, TEXTO, "Atualizando...");
  gfx->fillRect(20, 120, 280, 24, PAINEL);
  progresso();
}

const char *bloco(JsonDocument &doc) {
  if (estado != RECEBENDO) return "parado";
  static uint8_t dados[1536];
  const char *b64 = doc["b64"] | "";
  size_t pos = doc["pos"] | 0, n = 0;
  if (mbedtls_base64_decode(dados, sizeof dados, &n, (const uint8_t *)b64, strlen(b64)) || !n) return "formato";
  ultimo = millis();
  if (pos + n == recebido) return nullptr;  // repetido: a confirmacao anterior se perdeu
  if (pos != recebido || recebido + n > tamanho) return "ordem";
  if (Update.write(dados, n) != n) {
    fecha();
    return "gravacao";
  }
  mbedtls_sha256_update(&soma, dados, n);
  recebido += n;
  progresso();
  return nullptr;
}

const char *termina() {
  if (estado == PRONTO) return nullptr;
  if (estado != RECEBENDO || recebido != tamanho) return "incompleto";
  uint8_t h[32];
  char hex[65];
  mbedtls_sha256_finish(&soma, h);
  for (int i = 0; i < 32; i++) sprintf(hex + i * 2, "%02x", h[i]);
  if (sha != hex) {
    fecha();
    return "hash";
  }
  if (!Update.end()) {
    fecha();
    return "gravacao";
  }
  mbedtls_sha256_free(&soma);
  estado = PRONTO;
  ultimo = millis();
  tituloCentro(160, 190, 1, VERDE, "Reiniciando...");
  return nullptr;
}

void passo() {
  uint32_t parado = millis() - ultimo;
  if (estado == PRONTO && parado > 1500) ESP.restart();  // da tempo de a confirmacao chegar ao Mac
  if ((estado == PERGUNTA && parado > 120000) || (estado == RECEBENDO && parado > 90000)) fecha();
}

}  // namespace ota
