# Medidor de uso do Claude Code no CYD

O Mac soma os tokens dos registros locais (`~/.claude/projects`) e envia os totais pelo USB.
Nenhuma credencial é lida ou enviada, e a placa não usa Wi-Fi.

1. Grave `cyd_claude_uso.ino` (ESP32 Dev Module, Upload Speed 115200).
2. Rode `python3 host/medidor.py` (só usa a biblioteca padrão). Feche o Monitor Serial antes.

Toque nas abas para alternar entre **Hoje**, **Semana** e **Projetos**. O ponto no topo fica
vermelho após 60 s sem dados.

- **Tokens novos** = entrada + escrita de cache + saída. O cache lido aparece separado.
- Só conta o Claude Code usado neste Mac, não o claude.ai nem os limites do plano.
- `python3 host/medidor.py --json` mostra os dados sem usar a placa.
- Testes: `cd host && python3 -m unittest`
