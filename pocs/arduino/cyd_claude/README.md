# Painel do Claude Code no CYD

Mostra na placa (ESP32-2432S028) os tokens usados no Claude Code. O Mac soma os registros locais
(`~/.claude/projects`) e envia os totais pelo USB. Nenhuma credencial é lida, e a placa não usa Wi-Fi.

1. Grave `cyd_claude.ino` (ESP32 Dev Module, Upload Speed 115200).
2. Rode `python3 host/daemon.py` (só usa a biblioteca padrão).

O daemon é o único que pode usar a porta serial: pare-o antes de gravar ou abrir o Monitor Serial.
Se a placa for desconectada, ele espera e volta a enviar sozinho.
Se ela parar de responder, ele a reinicia pelo USB, no máximo 3 vezes por conexão.

Toque nas abas para alternar entre **Hoje**, **Semana** e **Projetos**. O ponto no topo fica
vermelho após 60 s sem dados.

- **Tokens novos** = entrada + escrita de cache + saída. O cache lido aparece separado.
- Só conta o Claude Code usado neste Mac, não o claude.ai nem os limites do plano.
- `python3 host/medidor.py --json` mostra os dados sem usar a placa.
- Testes: `cd host && python3 -m unittest`

## Protocolo

Uma mensagem JSON por linha, a 115200 baud, com no máximo 2048 bytes. Linhas inválidas são ignoradas.

| Direção | Mensagem | Quando |
|---|---|---|
| Mac → placa | `{"tipo":"uso","id":1,"hora":"10:00","dados":{...}}` | A cada 15 s e quando a placa inicia |
| Mac → placa | `{"tipo":"aba","id":2,"aba":0}` | Troca de tela sem toque, para testes |
| Placa → Mac | `{"tipo":"ok","id":1}` | Confirma a mensagem com esse `id` |
| Placa → Mac | `{"tipo":"pronto"}` | A placa iniciou |
| Placa → Mac | `{"tipo":"toque","x":10,"y":20,"ms":1234}` | Uma vez por toque |
