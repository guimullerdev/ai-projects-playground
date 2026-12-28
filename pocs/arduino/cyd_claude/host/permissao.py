"""Regras dos pedidos de permissao respondidos pela placa.

Na duvida, nada e aprovado: sem uma decisao daqui, vale a janela normal do Mac.
"""
import json
import secrets

from medidor import ascii_puro

VALIDADE = 24 * 3600.0  # segundos para responder na placa
MAX_FILA = 10
VISIVEIS = 3  # linhas da lista na placa
SO_ALERTA = ("AskUserQuestion", "ExitPlanMode")  # pedem uma resposta que a placa nao sabe dar
FORMATOS = ((2, 26, 4), (1, 52, 8))  # (tamanho da fonte, colunas, linhas) da area de texto
FORMATO_LISTA = ((1, 26, 6),)
DECISOES = ("allow", "deny")


def legivel(texto):
    return all(32 <= ord(c) < 127 for c in texto)


def quebrar(partes, colunas):
    return [p[i:i + colunas] for p in partes for i in range(0, max(1, len(p)), colunas)]


def montar_texto(ferramenta, entrada, formatos=FORMATOS):
    """Retorna (linhas, tamanho da fonte, completo).

    So e completo se a ferramenta e todos os campos aparecem inteiros e sem nenhum caractere trocado.
    A excecao e a "description" do Bash: ela nao e executada, entao perde os acentos ou fica de fora.
    """
    campos = dict(entrada) if isinstance(entrada, dict) else {}
    comentario = campos.pop("description", None) if ferramenta == "Bash" else None
    partes = [ferramenta] + ["%s: %s" % (nome, valor if isinstance(valor, str) else json.dumps(valor))
                             for nome, valor in campos.items()]
    if isinstance(entrada, dict) and all(map(legivel, partes)):
        opcoes = [partes]
        if isinstance(comentario, str):
            opcoes.insert(0, partes + ["(%s)" % " ".join(ascii_puro(comentario).split())])
        for opcao in opcoes:
            for tamanho, colunas, linhas in formatos:
                quebradas = quebrar(opcao, colunas)
                if all(map(legivel, opcao)) and len(quebradas) <= linhas:
                    return quebradas, tamanho, True
    tamanho, colunas, linhas = formatos[-1]
    visiveis = ["".join(c if legivel(c) else "?" for c in p[:colunas * linhas]) for p in partes[:linhas]]
    return quebrar(visiveis, colunas)[:linhas], tamanho, False


def encurtar_pasta(pasta, casa, limite=52):
    if pasta == casa or pasta.startswith(casa + "/"):
        pasta = "~" + pasta[len(casa):]
    pasta = "".join(c if legivel(c) else "?" for c in pasta)
    return pasta if len(pasta) <= limite else "..." + pasta[3 - limite:]


class Permissoes:
    """Pedidos a espera. Os primeiros aparecem em uma lista; um deles pode ser aberto na tela inteira."""

    def __init__(self):
        self.fila = []
        self.aberto = None  # "r" do pedido na tela inteira

    def adicionar(self, msg, canal, agora):
        """Coloca o pedido na fila. Retorna None se ele so puder ser respondido no Mac."""
        ferramenta = msg.get("ferramenta")
        if not isinstance(ferramenta, str) or ferramenta in SO_ALERTA or len(self.fila) >= MAX_FILA:
            return None
        pedido = {"r": secrets.token_hex(6), "canal": canal, "sessao": msg["sessao"], "pedido": msg.get("pedido"),
                  "pasta": str(msg.get("cwd") or ""), "ferramenta": ferramenta, "prazo": agora + VALIDADE,
                  "resumo": montar_texto(ferramenta, msg.get("entrada"), FORMATO_LISTA),
                  "inteiro": montar_texto(ferramenta, msg.get("entrada"))}
        self.fila.append(pedido)
        return pedido

    def _visivel(self, r):
        return next((p for p in self.fila[:VISIVEIS] if p["r"] == r), None)

    def abrir(self, r):
        """Mostra o pedido na tela inteira; None volta para a lista."""
        self.aberto = r if self._visivel(r) else None

    def responder(self, r, decisao, agora):
        """Tira da fila e retorna o pedido. So aprova o que a placa mostrou inteiro."""
        p = self._visivel(r)
        if p is None or decisao not in DECISOES or agora >= p["prazo"]:
            return None
        if decisao == "allow" and not (p["inteiro"] if self.aberto == r else p["resumo"])[2]:
            return None
        self.fila.remove(p)
        return p

    def tirar(self, condicao):
        fora = [p for p in self.fila if condicao(p)]
        self.fila = [p for p in self.fila if not condicao(p)]
        return fora

    def mensagem(self, casa):
        p = self._visivel(self.aberto)
        if p:
            linhas, tamanho, completo = p["inteiro"]
            return {"tipo": "permissao", "r": p["r"], "pasta": encurtar_pasta(p["pasta"], casa), "linhas": linhas,
                    "tam": tamanho, "aprovar": completo, "total": len(self.fila)}
        self.aberto = None
        return {"tipo": "pedidos", "total": len(self.fila), "itens": [
            {"r": p["r"], "pasta": encurtar_pasta(p["pasta"], casa, FORMATO_LISTA[0][1]),
             "linhas": p["resumo"][0], "aprovar": p["resumo"][2]} for p in self.fila[:VISIVEIS]]}
