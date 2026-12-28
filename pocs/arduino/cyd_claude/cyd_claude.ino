// Galeria de apps no ESP32-2432S028 (CYD). O primeiro app e o painel do Claude Code: mostra o uso, avisa quando
// uma sessao termina ou espera resposta e responde pedidos de permissao pelo toque.
// Conversa com host/daemon.py por USB ou, sem o cabo, por Wi-Fi (rede.h), uma mensagem JSON por linha
// (protocolo no README). Por Wi-Fi nao da para aprovar pedidos.
// Para criar um app integrado, veja "Criar um app" no README e as regras de tela em UI.md.
// Bibliotecas: Arduino_GFX_Library, XPT2046_Touchscreen e ArduinoJson.
// Placa na IDE: ESP32 Dev Module, Upload Speed 115200, Partition Scheme "Minimal SPIFFS (1.9MB APP with OTA)".
#include <SPI.h>
#include <XPT2046_Touchscreen.h>
#include "app_ajustes.h"
#include "app_claude.h"
#include "app_painel.h"
#include "app_relogio.h"
#include "atualizacao.h"

const int RAW_X_MIN = 200, RAW_X_MAX = 3700, RAW_Y_MIN = 240, RAW_Y_MAX = 3800;
const uint32_t SEM_DADOS_MS = 60000;
const uint32_t ESTAVEL_MS = 15, SOLTO_MS = 60;  // filtram o ruido do toque
const size_t LINHA_MAX = 2048;

SPIClass touchSPI(VSPI);
XPT2046_Touchscreen touch(33 /* CS */, 36 /* IRQ */);
String linha;
bool descartar = false;

void registraApps() {
  App a;
  a.id = "claude";
  a.nome = "Claude";
  a.versao = "1.1";
  a.resumo = "Uso, projetos, avisos e   aprovacoes do Claude Code";
  a.cor = LARANJA;
  a.icone = ICONE_CLAUDE;
  a.desenha = desenhaClaude;
  a.toca = tocaClaude;
  a.fecha = fechaClaude;
  a.cheio = claudeCheio;
  apps.push_back(a);

  a = App();
  a.id = "relogio";
  a.nome = "Relogio";
  a.versao = "1.0";
  a.resumo = "Hora e data";
  a.cor = AZUL;
  a.icone = ICONE_RELOGIO;
  a.desenha = desenhaRelogio;
  a.toca = [](int, int, uint32_t) {};
  a.passo = passoRelogio;
  apps.push_back(a);

  a = App();
  a.id = "ajustes";
  a.nome = "Ajustes";
  a.versao = "1.0";
  a.resumo = "Brilho, memoria e         aplicativos";
  a.cor = CINZA;
  a.icone = ICONE_AJUSTES;
  a.desenha = desenhaAjustes;
  a.toca = tocaAjustes;
  a.abre = abreAjustes;
  apps.push_back(a);

  carregaApps();
  String lista = ocultos();
  for (App &b : apps) b.oculto = lista.indexOf("," + b.id + ",") >= 0;
}

void abreClaude(bool pedidos) {
  aba = pedidos ? ABA_PEDIDOS : aba;
  abreApp(achaApp("claude"));
}

bool listaDePedidos() {
  return aba == ABA_PEDIDOS && totalPedidos;
}

// Diz ao Mac qual firmware esta rodando, para ele saber se uma atualizacao valeu.
void enviaEstado() {
  JsonDocument msg;
  msg["tipo"] = "estado";
  msg["sistema"] = SISTEMA_VERSAO;
  msg["particao"] = esp_ota_get_running_partition()->label;
  envia(msg);
}

void mudaOrigem(bool daRede) {
  static bool primeira = true;
  if (viaRede == daRede && !primeira) return;
  primeira = false;
  viaRede = daRede;
  enviaEstado();
  painelAviso = millis() - REPETE_ABERTO_MS;  // avisa logo qual app esta aberto
  if (!coberta() && aba == ABA_PEDIDOS) desenhaCorpo();
}

// Por Wi-Fi so entra o que esta aqui: nada que configure a rede ou abra um pedido de permissao.
bool valePorRede(const String &tipo, JsonDocument &doc) {
  if (tipo == "pedidos") return doc["total"] == 0;
  for (const char *t : {"uso", "alertas", "aviso", "atividade", "aba", "instalar", "remover", "apps", "painel", "ota", "bloco", "ota_fim"}) {
    if (tipo == t) return true;
  }
  return false;
}

// Navega sem tocar na tela, para testes pelo cabo. Nao aperta nenhum botao dos apps.
const char *trocaTela(const String &nome, JsonDocument &ok) {
  if (ocupada || janela.mostra.length()) return "ocupado";
  if (nome == "sistema") {
    if (vista != NO_APP) return "sem app aberto";
    vista = SISTEMA;
    desenhaTudo();
  } else if (nome == "") {
    vaiInicio();
  } else {
    if (achaApp(nome) < 0) return "nao instalado";
    abreApp(achaApp(nome));
  }
  ok["ram"] = ESP.getFreeHeap();
  ok["bloco"] = ESP.getMaxAllocHeap();
  return nullptr;
}

// Confirma com o mesmo id; se recusar, diz o motivo em "erro". Linhas que nao sao mensagens validas sao ignoradas.
void recebe(const String &json, bool daRede) {
  JsonDocument doc;
  if (deserializeJson(doc, json) || !doc["id"].is<uint32_t>()) return;
  uint32_t id = doc["id"];
  String tipo = doc["tipo"] | "";
  if (daRede && !valePorRede(tipo, doc)) return;
  mudaOrigem(daRede);
  if (!daRede && tipo != "wifi") rede::ultimoUsb = max<uint32_t>(1, millis());
  JsonDocument ok;
  const char *erro = nullptr;
  if (tipo == "wifi") {
    if (!rede::configura(doc)) erro = "formato";
  } else if (tipo == "uso" && doc["dados"].is<JsonObject>()) {
    recebeUso(doc);
    ota::confirmaFirmware();
  } else if (tipo == "alertas" && doc["total"].is<int>()) recebeAlertas(doc);
  else if (tipo == "aviso" && doc["n"].is<uint32_t>()) recebeAviso(doc);
  else if (tipo == "permissao" && doc["linhas"].is<JsonArray>()) recebePermissao(doc);
  else if (tipo == "pedidos" && doc["itens"].is<JsonArray>()) recebePedidos(doc);
  else if (tipo == "atividade" && doc["trabalhando"].is<int>()) trabalhando = doc["trabalhando"];
  else if (tipo == "aba" && doc["aba"].is<int>()) trocaAba(doc["aba"]);  // para testar sem tocar na tela
  else if (tipo == "tela") erro = trocaTela(doc["app"] | "", ok);
  else if (tipo == "instalar") erro = instalaApp(doc);
  else if (tipo == "remover") erro = removeApp(doc["app"] | "");
  else if (tipo == "apps") listaApps(ok);
  else if (tipo == "painel") erro = recebePainel(doc);
  else if (tipo == "ota") {
    erro = ota::pergunta(doc);
    ok["particao"] = esp_ota_get_running_partition()->label;
  }
  else if (tipo == "bloco") erro = ota::bloco(doc);
  else if (tipo == "ota_fim") erro = ota::termina();
  else erro = "tipo";
  ok["tipo"] = "ok";
  ok["id"] = id;
  if (erro) ok["erro"] = erro;
  envia(ok);
}

void leSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (!descartar && linha.length()) recebe(linha, false);
      linha = "";
      descartar = false;
    } else if (linha.length() >= LINHA_MAX) {
      descartar = true;
    } else if (c != '\r') {
      linha += c;
    }
  }
}

void leRede() {
  while (String *s = rede::proxima()) {
    recebe(*s, true);
    delete s;
  }
  static rede::Estado antes = rede::DESLIGADO;
  rede::Estado agora = rede::estado;
  if (agora == antes) return;
  antes = agora;
  JsonDocument msg;
  msg["tipo"] = "wifi";
  msg["estado"] = rede::NOMES[agora];
  serializeJson(msg, Serial);  // sempre pelo cabo: e o configurar_wifi.py que acompanha
  Serial.println();
  if (!temDados && !coberta() && aba != ABA_PEDIDOS) desenhaCorpo();
}

// Um toque gera uma mensagem, mesmo que o dedo continue na tela.
void leToque() {
  static bool encostado = false, enviado = false;
  static uint32_t inicio = 0, ultimoContato = 0;
  uint32_t agora = millis();
  if (!touch.tirqTouched() || !touch.touched()) {
    if (encostado && agora - ultimoContato > SOLTO_MS) encostado = false;
    return;
  }
  ultimoContato = agora;
  if (!encostado) {
    encostado = true;
    enviado = false;
    inicio = agora;
  }
  if (enviado || agora - inicio < ESTAVEL_MS) return;
  enviado = true;
  TS_Point p = touch.getPoint();
  int x = constrain(map(p.x, RAW_X_MIN, RAW_X_MAX, 0, LARGURA), 0, LARGURA - 1);
  int y = constrain(map(p.y, RAW_Y_MIN, RAW_Y_MAX, 0, ALTURA), 0, ALTURA - 1);
  JsonDocument msg;
  msg["tipo"] = "toque";
  msg["x"] = x;
  msg["y"] = y;
  msg["ms"] = inicio;
  envia(msg);
  if (ocupada) ota::toca(x, y, inicio);
  else tocaSistema(x, y, inicio);
}

void setup() {
  Serial.setRxBufferSize(LINHA_MAX);
  Serial.begin(115200);
  ota::inicia();
  for (int pino : {LED_R, LED_G, LED_B}) pinMode(pino, OUTPUT);
  led(false, false, false);
  gfx->begin();
  iniciaBrilho();
  touchSPI.begin(25 /* CLK */, 39 /* MISO */, 32 /* MOSI */, 33 /* CS */);
  touch.begin(touchSPI);
  touch.setRotation(1);
  rede::mudaFuso(leAjuste("fuso", "UTC0"));
  rede::inicia();
  registraApps();
  // Depois de uma pane, abre o Inicio: o ultimo app pode ser o culpado.
  esp_reset_reason_t motivo = esp_reset_reason();
  bool pane = motivo == ESP_RST_PANIC || motivo == ESP_RST_INT_WDT || motivo == ESP_RST_TASK_WDT || motivo == ESP_RST_WDT;
  int ultimo = pane ? -1 : achaApp(leAjuste("app", "claude"));
  if (ultimo >= 0) abreApp(ultimo);
  else desenhaTudo();
  JsonDocument msg;
  msg["tipo"] = "pronto";
  msg["sistema"] = SISTEMA_VERSAO;
  msg["motivo"] = (int)motivo;
  msg["ram_livre"] = ESP.getFreeHeap();
  msg["ram_total"] = ESP.getHeapSize();
  msg["psram"] = ESP.getPsramSize();
  msg["flash"] = ESP.getFlashChipSize();
  Serial.println();  // separa do texto de inicializacao do ESP32
  envia(msg);
}

void loop() {
  leSerial();
  leRede();
  leToque();
  ota::passo();
  passoSistema();
  passoLuz();
  if (conectado && millis() - ultimoDado > SEM_DADOS_MS) {
    conectado = false;
    aviso = Aviso();
    claudeSemMac();
  }
}
