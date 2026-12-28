// Apps instalados: um arquivo por app na memoria da placa. Instalar e atualizar chegam em uma mensagem do Mac.
#pragma once
#include <LittleFS.h>
#include <mbedtls/base64.h>
#include "sistema.h"

const int MAX_INSTALADOS = 10;
const size_t ICONE_BYTES = 288, RESERVA = 16384;  // espaco livre minimo para instalar
bool temDisco = false;

// Definidas em app_painel.h.
void desenhaPainel();
void tocaPainel(int x, int y, uint32_t inicio);
void abrePainel();
void fechaPainel();
void passoPainel();

String arquivoApp(const String &id) { return "/a_" + id; }
String arquivoDados(const String &id) { return "/d_" + id; }

bool idValido(const String &id) {
  if (!id.length() || id.length() > 16) return false;
  for (char c : id) if (!(islower(c) || isdigit(c) || c == '-')) return false;
  return true;
}

String leArquivo(const String &nome) {
  File f = LittleFS.open(nome, "r");
  String s = f ? f.readString() : String();
  f.close();
  return s;
}

// Grava ao lado e troca no fim: se a energia cair, fica a versao anterior.
bool gravaArquivo(const String &nome, const String &conteudo) {
  File f = LittleFS.open("/novo", "w");
  if (!f) return false;
  bool ok = f.print(conteudo) == conteudo.length();
  f.close();
  ok = ok && leArquivo("/novo") == conteudo && LittleFS.rename("/novo", nome);
  if (!ok) LittleFS.remove("/novo");
  return ok;
}

String ocultos() { return leAjuste("ocultos", ","); }

void ocultaApp(int i, bool oculto) {
  String lista = ocultos(), chave = "," + apps[i].id + ",";
  lista.replace(chave, ",");
  if (oculto) lista += apps[i].id + ",";
  gravaAjuste("ocultos", lista);
  apps[i].oculto = oculto;
}

// Retorna o motivo da recusa, ou nullptr.
const char *montaApp(JsonDocument &doc, App &a) {
  a.id = doc["app"] | "";
  a.nome = doc["nome"] | "";
  a.versao = doc["versao"] | "";
  a.resumo = doc["resumo"] | "";
  if (!idValido(a.id) || !a.nome.length() || a.nome.length() > 8 || !a.versao.length() || a.versao.length() > 8) return "formato";
  a.cor = RGB(strtoul(doc["cor"] | "57534E", nullptr, 16));
  const char *b64 = doc["icone"] | "";
  uint8_t *icone = (uint8_t *)malloc(ICONE_BYTES);
  size_t n = 0;
  if (!icone || mbedtls_base64_decode(icone, ICONE_BYTES, &n, (const uint8_t *)b64, strlen(b64)) || n != ICONE_BYTES) {
    free(icone);
    return "icone";
  }
  a.icone = icone;
  a.instalado = true;
  a.desenha = desenhaPainel;
  a.toca = tocaPainel;
  a.abre = abrePainel;
  a.fecha = fechaPainel;
  a.passo = passoPainel;
  a.oculto = ocultos().indexOf("," + a.id + ",") >= 0;
  return nullptr;
}

void carregaApps() {
  temDisco = LittleFS.begin(true);  // na primeira vez, formata
  if (!temDisco) return;
  LittleFS.remove("/novo");
  std::vector<String> nomes;
  File raiz = LittleFS.open("/");
  for (File f = raiz.openNextFile(); f; f = raiz.openNextFile()) {
    String nome = f.name();
    if (nome.startsWith("a_")) nomes.push_back("/" + nome);
  }
  raiz.close();
  for (String &nome : nomes) {
    JsonDocument doc;
    App a;
    if (!deserializeJson(doc, leArquivo(nome)) && !montaApp(doc, a) && achaApp(a.id) < 0) apps.push_back(a);
  }
}

size_t discoLivre() {
  return temDisco ? LittleFS.totalBytes() - LittleFS.usedBytes() : 0;
}

const char *instalaApp(JsonDocument &doc) {
  if (!temDisco) return "disco";
  App a;
  const char *erro = montaApp(doc, a);
  if (erro) return erro;
  int i = achaApp(a.id), instalados = 0;
  for (App &b : apps) instalados += b.instalado;
  if (i >= 0 && !apps[i].instalado) erro = "nome reservado";
  else if (i < 0 && (instalados >= MAX_INSTALADOS || discoLivre() < RESERVA)) erro = "espaco";
  if (!erro) {
    doc.remove("id");
    doc.remove("tipo");
    String conteudo;
    serializeJson(doc, conteudo);
    if (!gravaArquivo(arquivoApp(a.id), conteudo)) erro = "gravacao";
  }
  if (erro) {
    free((void *)a.icone);
    return erro;
  }
  if (i >= 0) {
    free((void *)apps[i].icone);
    apps[i] = a;
  } else {
    apps.push_back(a);  // no fim, para nao mudar o indice do app aberto
  }
  if (podeDesenhar() && (vista == INICIO || atual == i)) desenhaTudo();
  return nullptr;
}

const char *removeApp(const String &id) {
  int i = achaApp(id);
  if (i < 0 || !apps[i].instalado) return "nao instalado";
  bool aberto = vista != INICIO && atual == i;
  if (aberto) {
    vista = INICIO;
    fechaPainel();
    gravaAjuste("app", "");
  }
  ocultaApp(i, false);
  LittleFS.remove(arquivoApp(id));
  LittleFS.remove(arquivoDados(id));
  free((void *)apps[i].icone);
  apps.erase(apps.begin() + i);
  if (atual > i) atual--;
  else if (atual == i) atual = -1;
  if (podeDesenhar() && vista == INICIO) desenhaTudo();
  return nullptr;
}

void listaApps(JsonDocument &ok) {
  ok["sistema"] = SISTEMA_VERSAO;
  ok["livre"] = discoLivre();
  ok["ram"] = ESP.getFreeHeap();
  ok["bloco"] = ESP.getMaxAllocHeap();
  for (App &a : apps) {
    JsonArray l = ok["apps"].add<JsonArray>();
    l.add(a.id);
    l.add(a.versao);
    l.add(a.instalado ? 1 : 0);
    l.add(a.oculto ? 1 : 0);
  }
}
