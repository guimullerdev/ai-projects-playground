// Painel do Claude Code no ESP32-2432S028 (CYD): mostra o uso em tres telas, trocadas pelo toque.
// Conversa por USB com host/daemon.py, uma mensagem JSON por linha (protocolo no README).
// Bibliotecas: Arduino_GFX_Library, XPT2046_Touchscreen e ArduinoJson.
// Placa na IDE: ESP32 Dev Module, Upload Speed 115200.
#include <Arduino_GFX_Library.h>
#include <ArduinoJson.h>
#include <SPI.h>
#include <XPT2046_Touchscreen.h>

const int LARGURA = 320, ALTURA = 240;
const int TOPO = 28, ABAS_Y = 200;
const int RAW_X_MIN = 200, RAW_X_MAX = 3700, RAW_Y_MIN = 240, RAW_Y_MAX = 3800;
const uint32_t SEM_DADOS_MS = 60000;
const uint32_t ESTAVEL_MS = 15, SOLTO_MS = 60;  // filtram o ruido do toque
const size_t LINHA_MAX = 2048;

const uint16_t FUNDO = 0x0000, TEXTO = 0xFFFF, CINZA = 0x9CD3, PAINEL = 0x2124, LARANJA = 0xDBAA;
const char *ABAS[] = {"HOJE", "SEMANA", "PROJETOS"};

Arduino_DataBus *bus = new Arduino_ESP32SPI(2 /* DC */, 15 /* CS */, 14 /* SCK */, 13 /* MOSI */, 12 /* MISO */, HSPI);
Arduino_GFX *gfx = new Arduino_ILI9341(bus, GFX_NOT_DEFINED /* RST */, 1 /* rotation */);
SPIClass touchSPI(VSPI);
XPT2046_Touchscreen touch(33 /* CS */, 36 /* IRQ */);

JsonDocument dados;
String dadosTexto, linha, hora = "--:--";
bool temDados = false, conectado = false, descartar = false;
uint32_t ultimoDado = 0;
int aba = 0;

String curto(uint64_t n) {
  if (n >= 1000000000ULL) return String(n / 1e9, 2) + "B";
  if (n >= 1000000ULL) return String(n / 1e6, 1) + "M";
  if (n >= 1000ULL) return String(n / 1e3, 1) + "k";
  return String((uint32_t)n);
}

void texto(int x, int y, int tam, uint16_t cor, const String &s) {
  gfx->setTextSize(tam);
  gfx->setTextColor(cor);
  gfx->setCursor(x, y);
  gfx->print(s);
}

void textoDireita(int x, int y, int tam, uint16_t cor, const String &s) {
  texto(x - s.length() * 6 * tam, y, tam, cor, s);
}

void desenhaTopo() {
  gfx->fillRect(0, 0, LARGURA, TOPO, PAINEL);
  texto(8, 7, 2, LARANJA, "Claude Code");
  textoDireita(LARGURA - 24, 7, 2, TEXTO, hora);
  gfx->fillCircle(LARGURA - 12, 14, 5, conectado ? 0x07E0 : 0xF800);
}

void desenhaAbas() {
  int w = LARGURA / 3;
  for (int i = 0; i < 3; i++) {
    int larg = i == 2 ? LARGURA - 2 * w : w;
    gfx->fillRect(i * w, ABAS_Y, larg - 2, ALTURA - ABAS_Y, i == aba ? LARANJA : PAINEL);
    texto(i * w + (larg - 2 - (int)strlen(ABAS[i]) * 12) / 2, ABAS_Y + 13, 2, i == aba ? FUNDO : TEXTO, ABAS[i]);
  }
}

void desenhaTotais(JsonObject t) {
  uint64_t entrada = t["entrada"], saida = t["saida"], cache = t["cache"];
  texto(8, 38, 1, CINZA, "TOKENS NOVOS (entrada + saida)");
  texto(8, 52, 5, TEXTO, curto(entrada + saida));
  const char *nomes[] = {"Entrada", "Saida", "Cache lido", "Respostas"};
  String valores[] = {curto(entrada), curto(saida), curto(cache), String(t["respostas"].as<uint32_t>())};
  for (int i = 0; i < 4; i++) {
    texto(8, 104 + i * 23, 2, CINZA, nomes[i]);
    textoDireita(LARGURA - 8, 104 + i * 23, 2, TEXTO, valores[i]);
  }
}

void desenhaSemana() {
  uint64_t entrada = dados["semana"]["entrada"], saida = dados["semana"]["saida"];
  texto(8, 38, 1, CINZA, "TOKENS NOVOS, ULTIMOS 7 DIAS");
  texto(8, 52, 3, TEXTO, curto(entrada + saida));
  uint64_t maior = 1;
  for (JsonArray d : dados["dias"].as<JsonArray>()) maior = max(maior, d[1].as<uint64_t>());
  int i = 0;
  for (JsonArray d : dados["dias"].as<JsonArray>()) {
    uint64_t v = d[1];
    int x = 8 + i * 44, h = v * 80 / maior;
    if (v && h < 2) h = 2;
    String rotulo = v ? curto(v) : "-";
    texto(x + (38 - (int)rotulo.length() * 6) / 2, 176 - h - 10, 1, CINZA, rotulo);
    gfx->fillRect(x, 176 - h, 38, h, i == 6 ? LARANJA : CINZA);
    texto(x + 13, 180, 2, i == 6 ? LARANJA : TEXTO, d[0].as<const char *>());
    i++;
  }
}

void desenhaProjetos() {
  JsonArray lista = dados["projetos"];
  texto(8, 36, 1, CINZA, "TOKENS NOVOS POR PROJETO, 7 DIAS");
  uint64_t maior = lista.size() ? max<uint64_t>(1, lista[0][1].as<uint64_t>()) : 1;
  int y = 50;
  for (JsonArray p : lista) {
    uint64_t v = p[1];
    String nome = p[0].as<const char *>();
    if (nome.length() > 18) nome = nome.substring(0, 17) + "~";
    texto(8, y, 2, TEXTO, nome);
    textoDireita(LARGURA - 8, y, 2, LARANJA, curto(v));
    gfx->fillRect(8, y + 18, max(2, (int)(v * 304 / maior)), 4, LARANJA);
    y += 29;
  }
  if (!lista.size()) texto(8, 100, 2, CINZA, "Sem uso na semana");
}

void desenhaCorpo() {
  gfx->fillRect(0, TOPO, LARGURA, ABAS_Y - TOPO, FUNDO);
  if (!temDados) {
    texto(8, 90, 2, TEXTO, "Aguardando o Mac...");
    texto(8, 118, 1, CINZA, "Rode: python3 host/daemon.py");
  } else if (aba == 0) {
    desenhaTotais(dados["hoje"]);
  } else if (aba == 1) {
    desenhaSemana();
  } else {
    desenhaProjetos();
  }
}

void envia(JsonDocument &msg) {
  serializeJson(msg, Serial);
  Serial.println();
}

void trocaAba(int nova) {
  if (nova < 0 || nova > 2 || nova == aba) return;
  aba = nova;
  desenhaAbas();
  desenhaCorpo();
}

void recebeUso(JsonDocument &doc) {
  String novaHora = doc["hora"] | "--:--";
  bool mudouTopo = !conectado || novaHora != hora;
  hora = novaHora;
  conectado = true;
  ultimoDado = millis();
  if (mudouTopo) desenhaTopo();
  String novo;
  serializeJson(doc["dados"], novo);
  if (novo == dadosTexto) return;  // so redesenha quando muda, para nao piscar
  dadosTexto = novo;
  dados.set(doc["dados"]);
  temDados = true;
  desenhaCorpo();
}

// Confirma com o mesmo id. Linhas que nao sao mensagens validas sao ignoradas.
void recebe(const String &json) {
  JsonDocument doc;
  if (deserializeJson(doc, json) || !doc["id"].is<uint32_t>()) return;
  String tipo = doc["tipo"] | "";
  if (tipo == "uso" && doc["dados"].is<JsonObject>()) recebeUso(doc);
  else if (tipo == "aba" && doc["aba"].is<int>()) trocaAba(doc["aba"]);  // para testar sem tocar na tela
  else return;
  JsonDocument ok;
  ok["tipo"] = "ok";
  ok["id"] = doc["id"];
  envia(ok);
}

void leSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      if (!descartar && linha.length()) recebe(linha);
      linha = "";
      descartar = false;
    } else if (linha.length() >= LINHA_MAX) {
      descartar = true;
    } else if (c != '\r') {
      linha += c;
    }
  }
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
  if (y >= ABAS_Y - 10) trocaAba(min(2, x / (LARGURA / 3)));
}

void setup() {
  Serial.setRxBufferSize(LINHA_MAX);
  Serial.begin(115200);
  pinMode(21, OUTPUT);  // luz de fundo
  digitalWrite(21, HIGH);
  gfx->begin();
  touchSPI.begin(25 /* CLK */, 39 /* MISO */, 32 /* MOSI */, 33 /* CS */);
  touch.begin(touchSPI);
  touch.setRotation(1);
  gfx->fillScreen(FUNDO);
  desenhaTopo();
  desenhaAbas();
  desenhaCorpo();
  JsonDocument msg;
  msg["tipo"] = "pronto";
  Serial.println();  // separa do texto de inicializacao do ESP32
  envia(msg);
}

void loop() {
  leSerial();
  leToque();
  if (conectado && millis() - ultimoDado > SEM_DADOS_MS) {
    conectado = false;
    desenhaTopo();
  }
}
