# Painel do Claude Code no CYD

Mostra na placa (ESP32-2432S028) os tokens usados no Claude Code e avisa quando uma sessão termina
ou espera você. O Mac soma os registros locais
(`~/.claude/projects`) e envia os totais pelo USB. Nenhuma credencial é lida, e a placa não usa Wi-Fi.

1. Grave `cyd_claude.ino` (ESP32 Dev Module, Upload Speed 115200).
2. Rode `python3 host/daemon.py` (só usa a biblioteca padrão).
3. Para receber os avisos, veja a mudança com `python3 host/instalar.py --dry-run` e aplique com
   `--instalar`. Vale para as sessões abertas depois disso.

O daemon é o único que pode usar a porta serial: pare-o antes de gravar ou abrir o Monitor Serial.
Se a placa for desconectada, ele espera e volta a enviar sozinho.
Se ela parar de responder, ele a reinicia pelo USB, no máximo 3 vezes por conexão.

Toque nas abas para alternar entre **Hoje**, **Semana** e **Projetos**. O ponto no topo fica
vermelho após 60 s sem dados.

## Avisos

| Tela | LED | Quando |
|---|---|---|
| ESPERA VOCE | Amarelo | O Claude pediu permissão |
| TERMINOU | Verde | A sessão terminou de responder |
| PAROU: ERRO | Vermelho | A resposta parou por erro da API |

O aviso some quando você responde, manda outra mensagem na sessão ou toca em **OK**. "+N" indica outras
sessões com aviso. Se você **negar** um pedido e o Claude continuar trabalhando,
o aviso pode ficar até ele terminar. Sem o daemon, os avisos somem após 60 s.

Os hooks enviam ao daemon o evento, a pasta da sessão e o nome da ferramenta, por um socket que só a sua
conta acessa. O comando não é enviado. Com o daemon desligado, eles não fazem nada.
`python3 host/instalar.py --remover` desfaz a instalação e preserva os outros hooks. Os backups do
`settings.json` ficam em `~/Library/Application Support/cyd-claude/`.

## Detalhes

- **Tokens novos** = entrada + escrita de cache + saída. O cache lido aparece separado.
- Só conta o Claude Code usado neste Mac, não o claude.ai nem os limites do plano.
- `python3 host/medidor.py --json` mostra os dados sem usar a placa.
- Testes: `cd host && python3 -m unittest`

## Protocolo

Uma mensagem JSON por linha, a 115200 baud, com no máximo 2048 bytes. Linhas inválidas são ignoradas.

| Direção | Mensagem | Quando |
|---|---|---|
| Mac → placa | `{"tipo":"uso","id":1,"hora":"10:00","dados":{...}}` | A cada 15 s e quando a placa inicia |
| Mac → placa | `{"tipo":"alertas","id":3,"total":1,"n":7,"estado":"espera","projeto":"x","detalhe":"Bash","hora":"10:00"}` | Quando os avisos mudam (`total` 0 limpa a tela) |
| Mac → placa | `{"tipo":"aba","id":2,"aba":0}` | Troca de tela sem toque, para testes |
| Placa → Mac | `{"tipo":"ok","id":1}` | Confirma a mensagem com esse `id` |
| Placa → Mac | `{"tipo":"pronto"}` | A placa iniciou |
| Placa → Mac | `{"tipo":"toque","x":10,"y":20,"ms":1234}` | Uma vez por toque |
| Placa → Mac | `{"tipo":"dispensar","n":7}` | Toque em OK no aviso `n` |
