# Galeria de apps no CYD

A placa (ESP32-2432S028) liga em uma tela com vários apps. O principal é o painel do Claude Code, descrito
abaixo. As regras de tela estão em [UI.md](UI.md), e as fases, em [PLAN.md](../PLAN.md).

| App | Tipo | O que mostra |
|---|---|---|
| Claude | Integrado | Uso, projetos, avisos e aprovações |
| Relogio | Integrado | Hora e data |
| Ajustes | Integrado | Brilho, memória e a lista de aplicativos |
| Clima | Instalado | Tempo agora, máximas e chance de chuva na semana |
| Mac | Instalado | Bateria, disco e carga do Mac |

- **Abrir:** toque no ícone. **Sair:** toque na hora, no canto de baixo à esquerda, e depois em **INICIO**.
- Com outro app aberto, um pedido ou aviso do Claude aparece em uma janela. **ABRIR** leva a ele, e **DEPOIS**
  só esconde a janela.

## Painel do Claude

Mostra na placa (ESP32-2432S028) os tokens usados no Claude Code e avisa quando uma sessão termina
ou espera você. Pedidos de permissão podem ser respondidos pelo toque. O Mac soma os registros locais
(`~/.claude/projects`) e envia os totais pelo USB ou, se você configurar, por Wi-Fi. Nenhuma credencial do Claude é lida.

1. Grave `cyd_claude.ino` (ESP32 Dev Module, Upload Speed 115200, Partition Scheme **Minimal SPIFFS (1.9MB APP
   with OTA/128KB SPIFFS)**).
2. Rode `python3 host/daemon.py` (só usa a biblioteca padrão).
3. Para receber os avisos, veja a mudança com `python3 host/instalar.py --dry-run` e aplique com
   `--instalar`. Vale para as sessões abertas depois disso.

O daemon é o único que pode usar a porta serial: pare-o antes de gravar ou abrir o Monitor Serial.
Se a placa for desconectada, ele espera e volta a enviar sozinho.
Se ela parar de responder, ele a reinicia pelo USB, no máximo 3 vezes por conexão.

Toque nas abas para alternar entre **USO**, **PROJETOS** e **APROVAR**. Na aba USO, o botão ao lado do total
alterna entre hoje e os últimos 7 dias. O botão com a hora, no pé do menu, abre a
tela Sistema. O ponto nele fica vermelho após 60 s sem dados. Pontos girando em volta dele mostram que há sessões trabalhando, com o total ao
lado; as que esperam uma resposta sua não contam. Uma sessão sem sinal por 30 minutos sai da conta.

## Apps instalados

Entram e saem sem gravar o firmware, pelo cabo ou por Wi-Fi, com o daemon rodando:

```bash
python3 host/apps.py listar
python3 host/apps.py instalar clima     # nome em ../apps ou uma pasta
python3 host/apps.py atualizar          # os que mudaram de versão na biblioteca
python3 host/apps.py remover clima
```

Na placa, **Ajustes > APLICATIVOS** oculta, mostra e remove. Cabem até 10 apps instalados.

| Ação | O que acontece | Como desfazer | Vale para |
|---|---|---|---|
| OCULTAR | Sai do Início, mas continua na placa | Tocar em MOSTRAR | Todos, menos Claude e Ajustes |
| REMOVER | É apagado da placa | Instalar de novo pelo Mac | Só os instalados |

O Clima envia só as coordenadas da cidade ao [Open-Meteo](https://open-meteo.com). Para trocar a cidade, edite
`~/Library/Application Support/cyd-claude/apps/clima/config.json`. O arquivo é mantido nas atualizações.

### Criar um app

Crie `../apps/<nome>/` com três arquivos:

- `app.json`: `id`, `nome` (até 8 letras), `versao`, `resumo` (até 50), `cor` e `intervalo` em segundos.
- `icone.png`: uma cor sobre fundo transparente. Vira 48x48.
- `dados.py`: imprime `{"telas": [[bloco, ...], ...]}` em JSON. Os blocos e as alturas estão em [UI.md](UI.md).

```python
import json
print(json.dumps({"telas": [[
    {"t": "titulo", "v": "Exemplo"},
    {"t": "barra", "r": "Meta", "v": "70%", "p": 70},
    {"t": "botao", "v": "SOMAR", "a": "somar"},   # roda "dados.py somar" no Mac
]]}))
```

`python3 host/apps.py testar <nome>` confere o app sem usar a placa. O `dados.py` só roda com o app aberto, por
no máximo 20 s, e **com as permissões da sua conta**: instale só o que você leu.

Um app que precisa de código na placa, como um jogo, é integrado: crie um `app_<nome>.h` como o
`app_relogio.h`, registre-o em `registraApps()`, ponha o ícone em `icones/`, rode `python3 host/icone.py` e grave.

## Atualizar o firmware sem o cabo

`python3 host/atualizar.py` compila e envia o firmware pela conexão do daemon. A placa pergunta antes, e só
grava depois do toque em **ATUALIZAR**. Se o código novo travar ou não falar com o Mac em 3 minutos, ela volta
ao anterior. Aumente `SISTEMA_VERSAO` em `base.h` a cada mudança.

## Wi-Fi

Com o Wi-Fi configurado, a placa pode ficar em um powerbank e receber o uso e os avisos pela rede local.
**Aprovar pedidos continua só pelo cabo**: por Wi-Fi, um pedido aparece como o aviso ESPERA VOCE.

1. Com a placa no USB e o daemon parado, rode `python3 host/configurar_wifi.py` e digite o nome e a senha da
   rede. Ele grava a placa e confere se ela chega ao Mac.
2. Rode `python3 host/daemon.py` e ligue a placa no powerbank.

- A rede precisa ter 2,4 GHz, e o Mac precisa estar nela, acordado e com o daemon rodando.
- O cabo tem prioridade. Sem ele, a placa passa para o Wi-Fi em cerca de 10 s ao ligar, ou 40 s depois da
  última mensagem pelo cabo.
- O daemon escuta na porta 47800. Se o firewall do macOS perguntar, permita conexões de entrada.
- Alguns powerbanks desligam sozinhos quando o consumo é baixo.

A conexão usa TLS. A placa só aceita o certificado do seu Mac, e o Mac só aceita a placa que tem a chave
gravada pelo cabo. A senha do Wi-Fi não fica no Mac, mas fica na placa **sem criptografia**: quem tiver a placa
em mãos pode extraí-la. `python3 host/configurar_wifi.py --esquecer` apaga tudo da placa e do Mac.

## Avisos

| Tela | LED | Quando |
|---|---|---|
| ESPERA VOCE | Amarelo | O Claude pediu permissão |
| TERMINOU | Verde | A sessão terminou de responder |
| PAROU: ERRO | Vermelho | A resposta parou por erro da API |

O aviso some quando você responde, manda outra mensagem na sessão ou toca em **OK**. "+N" indica outras
sessões com aviso. Sem o daemon, os avisos somem após 60 s.

## Avisos do Mac

A placa avisa sobre a bateria, o disco e o processador do Mac, pelo cabo ou por Wi-Fi, em qualquer app. O Mac é
lido a cada 60 s.

| Aviso | Quando | Volta a valer |
|---|---|---|
| Bateria fraca | fora da tomada, 20% ou menos | na tomada ou acima de 25% |
| Bateria no fim (vermelho) | fora da tomada, 10% ou menos | na tomada ou acima de 25% |
| Disco quase cheio | 90% ou mais em uso | abaixo de 88% |
| Processador no limite | carga média de 5 min igual ou maior que o número de núcleos | abaixo de 70% dos núcleos, e 30 min depois do anterior |

- Cada ocorrência gera um aviso. Ele some sozinho quando a situação melhora.
- Vários avisos entram em fila, um por vez.
- Se o daemon reiniciar com a situação ainda ruim, o aviso aparece de novo.
- A janela tem título amarelo (atenção) ou vermelho (bateria em 10% ou menos), com os botões OK e ABRIR. ABRIR
  abre o app Mac. Sem o app Mac instalado, só OK.
- Ordem: pedidos, avisos do Claude e, por último, avisos do Mac. Os do Mac aparecem também dentro do Claude, menos
  quando um aviso ou pedido dele ocupa a tela inteira, ou na aba APROVAR com pedidos na lista.
- Os limites ficam em `host/vigias.py`.

## Pedidos de permissão

Os pedidos ficam em uma lista na aba **APROVAR**, sem cobrir a tela. Quando há algum, a aba fica amarela com
o total e o LED acende em amarelo. A lista mostra os três mais antigos, e cada um pode ser respondido em
qualquer ordem.

| Botão | Efeito |
|---|---|
| NAO | O comando não roda, e o Claude é avisado |
| SIM | O comando roda |
| VER | No lugar do SIM quando o texto não cabe na lista: abre o pedido na tela inteira |

A janela do Mac continua valendo o tempo todo: vale a primeira resposta. Um pedido espera até 24 horas. Se o
prazo acabar, o cabo soltar ou algo falhar, nada é aprovado e o pedido fica só no Mac.

Só dá para aprovar quando o pedido **inteiro** cabe na tela e só tem letras, números e símbolos sem acento.
Comandos longos demais, com acentos ou de várias linhas só podem ser negados na placa ou respondidos no Mac.
A descrição que o Claude dá ao comando aparece entre parênteses, sem acentos, e some se não couber.
Perguntas do Claude, aprovação de planos e o modo `claude -p` não passam pelos botões.

**Quem estiver perto da placa pode ler e aprovar os pedidos.** Se você permitir no Mac, o pedido sai da placa
quando o comando terminar.

## Privacidade

Os hooks avisam o daemon por um socket que só a sua conta acessa. Nos pedidos de permissão, o comando vai
até a placa pelo USB, mas não é gravado em nenhum registro. Com o daemon desligado, eles não fazem nada.
`python3 host/instalar.py --remover` desfaz a instalação e preserva os outros hooks. Os backups do
`settings.json` ficam em `~/Library/Application Support/cyd-claude/`.

## Detalhes

- **Tokens novos** = entrada + escrita de cache + saída. O cache lido aparece separado.
- Só conta o Claude Code usado neste Mac, não o claude.ai nem os limites do plano.
- `python3 host/medidor.py --json` mostra os dados sem usar a placa.
- Testes: `cd host && python3 -m unittest`

## Protocolo

Uma mensagem JSON por linha, com no máximo 2048 bytes, a 115200 baud pelo USB ou por TLS na porta 47800.
Linhas inválidas são ignoradas. Por Wi-Fi, `permissao`, `decisao`, `abrir`, `fechar`, `tela` e `wifi` não valem, e
`pedidos` vai sempre vazia.

| Direção | Mensagem | Quando |
|---|---|---|
| Mac → placa | `{"tipo":"uso","id":1,"hora":"10:00","dados":{...}}` | A cada 15 s e quando a placa inicia |
| Mac → placa | `{"tipo":"alertas","id":3,"total":1,"n":7,"estado":"espera","projeto":"x","detalhe":"Bash","hora":"10:00"}` | Quando os avisos mudam (`total` 0 limpa a tela) |
| Mac → placa | `{"tipo":"pedidos","id":4,"total":1,"itens":[{"r":"ab12","pasta":"~/x","linhas":["Bash","command: ls"],"aprovar":true}]}` | Lista de pedidos, com até 3 itens |
| Mac → placa | `{"tipo":"permissao","id":5,"r":"ab12","pasta":"~/x","linhas":["Bash","command: ls"],"tam":2,"aprovar":true,"total":1}` | Um pedido na tela inteira |
| Mac → placa | `{"tipo":"atividade","id":6,"trabalhando":2}` | Quando muda o número de sessões trabalhando |
| Mac → placa | `{"tipo":"aviso","id":6,"n":3,"titulo":"Bateria fraca","texto":"18%, fora da tomada","nivel":"atencao","app":"mac"}` | Aviso do Mac (`nivel` é `atencao` ou `erro`; `n` 0 limpa) |
| Mac → placa | `{"tipo":"aba","id":2,"aba":0}` | Troca de tela sem toque, para testes |
| Placa → Mac | `{"tipo":"ok","id":1}` | Confirma a mensagem com esse `id`; se recusou, traz o motivo em `erro` |
| Placa → Mac | `{"tipo":"pronto","ram_livre":1,"ram_total":1,"psram":0,"flash":1}` | A placa iniciou |
| Placa → Mac | `{"tipo":"toque","x":10,"y":20,"ms":1234}` | Uma vez por toque |
| Placa → Mac | `{"tipo":"dispensar","n":7}` | Toque em OK no aviso `n` |
| Placa → Mac | `{"tipo":"dispensar_aviso","n":3}` | Toque em OK no aviso do Mac `n` |
| Placa → Mac | `{"tipo":"decisao","r":"ab12","d":"allow"}` | Resposta ao pedido `r`: `allow` ou `deny` |
| Placa → Mac | `{"tipo":"abrir","r":"ab12"}` ou `{"tipo":"fechar"}` | Abre o pedido na tela inteira ou volta para a lista |
| Mac → placa | `{"tipo":"wifi","id":1,"ssid":"...","senha":"...","host":"...","ip":"...","porta":47800,"chave":"...","cert":"..."}` | Só pelo USB, ao configurar (`ssid` vazio apaga) |
| Placa → Mac | `{"tipo":"wifi","estado":"sem_mac"}` | Pelo USB, quando muda: `desligado`, `sem_wifi`, `sem_mac` ou `ligado` |
| Placa → Mac | `{"tipo":"ola","chave":"..."}` | Primeira mensagem por Wi-Fi |
| Mac → placa | `{"tipo":"instalar","id":7,"app":"clima","nome":"Clima","versao":"1.0","resumo":"...","cor":"0F766E","icone":"<base64>"}` | Instala ou atualiza um app |
| Mac → placa | `{"tipo":"remover","id":8,"app":"clima"}` ou `{"tipo":"apps","id":9}` | Remove; ou lista os apps no `ok` |
| Mac → placa | `{"tipo":"painel","id":10,"app":"clima","quando":"10:42","telas":[[...]]}` | Dados do app aberto, ou `erro` |
| Mac → placa | `{"tipo":"tela","id":11,"app":"relogio"}` | Navega sem toque, para testes (só pelo USB) |
| Mac → placa | `ota` (`tam`, `sha`, `versao`), `bloco` (`pos`, `b64`) e `ota_fim` | Envio de firmware |
| Placa → Mac | `{"tipo":"aberto","app":"clima"}` | App instalado aberto, a cada 15 s; vazio ao fechar |
| Placa → Mac | `{"tipo":"acao","app":"clima","acao":"atualizar","n":1234}` | Toque em um botão do app |
| Placa → Mac | `{"tipo":"ota","aceita":true}` | Resposta à pergunta de atualização |
| Placa → Mac | `{"tipo":"estado","sistema":"1.0","particao":"app0"}` | Ao começar a falar com o Mac |
