# Plan — Controle do Claude Code no CYD

> Goal: a placa na mesa avisa quando uma sessão do Claude Code termina ou espera resposta e permite aprovar ou negar permissões pelo toque, sem perder o medidor de uso.
> Out of scope: Wi-Fi, nuvem, mais de um Mac ou usuário, "permitir sempre", responder perguntas ou digitar prompts pela placa, app gráfico no Mac.

## Phase 1 — Testar como os hooks se comportam

- **Goal:** saber, com evidência, se a placa pode decidir permissões no app desktop e no terminal.
- **Depends on:** —
- **Scope:**
  - Criar um hook descartável que grava horário e evento e pode esperar, permitir, negar ou sair sem decisão. Registrar só em `.claude/settings.local.json` de uma pasta de teste fora do repositório.
  - No desktop e no terminal, observar `PermissionRequest`, `Notification`, `Stop`, `UserPromptSubmit` e `PostToolUse`, e verificar se o prompt do Mac continua respondível enquanto o hook espera.
  - Descobrir o que acontece com o hook quando a resposta vem do Mac (processo encerrado, conexão fechada ou nada) e qual evento serve para limpar o pedido.
  - Conferir se o `tool_input` recebido é o que será executado, já que o hook `PreToolUse` do rtk pode reescrever o comando.
  - Registrar em `NOTAS-HOOKS.md` os resultados, o tempo de espera escolhido e a decisão sobre a Fase 4.
- **UI:** none — só mede o comportamento dos hooks no Mac.
- **Out of scope:** firmware, daemon e `~/.claude/settings.json`.
- **Likely files:** `pocs/arduino/NOTAS-HOOKS.md`
- **Done criteria:** `NOTAS-HOOKS.md` tem, para desktop e terminal, o resultado observado de: permitir, negar, sair sem decisão, estourar o tempo e responder no Mac com o hook esperando, com horários e sem conteúdo sensível. O arquivo termina com uma decisão: Fase 4 nos dois ambientes, só em um, ou cancelada.
- **Risk:** o terminal pode travar o prompt durante a espera. Nesse caso, reduzir a espera ou deixar o terminal só com alertas.
- [x] done

## Phase 2 — Daemon único e serial nos dois sentidos

- **Goal:** um só processo cuida da serial, recebe toques na hora e mantém o medidor funcionando.
- **Depends on:** Phase 1
- **Scope:**
  - Renomear a pasta e o sketch de `cyd_claude_uso` para `cyd_claude` com `git mv` e atualizar o README.
  - Criar `host/daemon.py` com laço `select`: leitura contínua sem descartar a entrada, reconexão automática e uso enviado a cada 15 s. A leitura dos registros roda em outra thread, para não atrasar toques.
  - Transformar `medidor.py` no módulo de coleta, mantendo `--json`. O envio pela serial sai dele.
  - Usar uma linha JSON por mensagem, com `tipo` e `id`. A placa confirma com o mesmo `id`, envia `pronto` ao iniciar e `toque` ao ser tocada. Linhas inválidas ou longas demais são ignoradas.
  - Impedir dois daemons na mesma porta com uma trava de arquivo.
- **UI:** telas Hoje, Semana e Projetos — sem mudança visual.
- **Out of scope:** hooks, socket e telas novas.
- **Likely files:** `pocs/arduino/cyd_claude/cyd_claude.ino`, `pocs/arduino/cyd_claude/host/daemon.py`, `pocs/arduino/cyd_claude/host/medidor.py`, `pocs/arduino/cyd_claude/host/test_daemon.py`, `pocs/arduino/cyd_claude/README.md`
- **Done criteria:**
  - `cd pocs/arduino/cyd_claude/host && python3 -m unittest` verde, com testes em pseudo-terminal (`pty`) para linha partida, lixo na serial, desconexão e toque durante o envio de uso.
  - O sketch compila com o `arduino-cli`.
  - Na placa, 10 toques seguidos geram 10 linhas no registro do daemon, cada uma em menos de 0,5 s.
  - Após tirar e recolocar o cabo, os dados voltam em até 20 s.
- **Risk:** abrir a porta pode reiniciar a placa. O daemon reenvia o estado sempre que receber `pronto`.
- [x] done

## Phase 3 — Alertas de sessão

- **Goal:** ver na placa, em segundos, qual sessão terminou ou está esperando.
- **Depends on:** Phase 2
- **Scope:**
  - Abrir no daemon um socket Unix em `~/Library/Application Support/cyd-claude/` (pasta 0700, socket 0600).
  - Criar `host/gancho.py`, que envia o evento e sai sempre com código 0 e sem saída, com no máximo 200 ms para conectar.
  - `Stop` gera "terminou" e `PermissionRequest` gera "esperando". `Notification` do tipo `permission_prompt` cobre os casos sem esse evento, sem duplicar. `UserPromptSubmit` e o sinal escolhido na Fase 1 limpam o alerta.
  - Mostrar a tela de alerta para todas as sessões, uma entrada por sessão, com LED e sem som. Testar antes os pinos do LED (4, 16 e 17, ativo em nível baixo).
  - Criar `host/instalar.py` com `--dry-run`, `--instalar` e `--remover`: faz backup, preserva os hooks existentes, grava de forma atômica e pode rodar várias vezes.
- **UI:** tela de alerta — nova: projeto, estado, horário, contador "+N" e botão "OK". Ao fechar, volta para a aba anterior. Sem conexão com o daemon, o ponto do topo fica vermelho e os alertas somem.
- **Out of scope:** responder permissões (o gancho nunca devolve decisão nesta fase) e alerta sonoro.
- **Likely files:** `pocs/arduino/cyd_claude/cyd_claude.ino`, `pocs/arduino/cyd_claude/host/daemon.py`, `pocs/arduino/cyd_claude/host/gancho.py`, `pocs/arduino/cyd_claude/host/instalar.py`, `pocs/arduino/cyd_claude/host/test_gancho.py`, `pocs/arduino/cyd_claude/host/test_instalar.py`
- **Done criteria:**
  - Testes verdes: instalar duas vezes não duplica nada, remover preserva os hooks que não são nossos, JSON inválido em `settings.json` aborta sem alterar o arquivo, e o socket tem modo 0600.
  - Uma sessão real no app desktop que termina aparece na placa em até 2 s. Uma que pede permissão também, e o alerta some quando ela é respondida.
  - Com o daemon desligado, 20 execuções do gancho ficam abaixo de 150 ms cada, sem saída.
- **Risk:** instalar altera `~/.claude/settings.json`. Mostrar o `--dry-run` e só aplicar com o OK do usuário.
- [x] done

## Phase 4 — Aprovar ou negar pelo toque

- **Goal:** responder a um pedido de permissão pela placa sem risco de aprovar a coisa errada.
- **Depends on:** Phase 3 (só executar com decisão favorável da Fase 1)
- **Scope:**
  - O gancho de `PermissionRequest` espera a resposta pelo socket até o limite definido na Fase 1. Tempo esgotado, placa ausente, erro ou desconexão terminam sem decisão, e o prompt normal do Mac continua valendo.
  - Cada pedido tem `id` aleatório e validade. O daemon só aceita o toque se o `id` for o que está na tela, estiver no prazo, não tiver sido respondido e o gancho ainda estiver conectado. Pedidos simultâneos entram em fila.
  - Vale para qualquer ferramenta, mas "Aprovar" só aparece se o `tool_input` inteiro couber na tela em ASCII imprimível. Nos demais casos ficam só "Negar" e "No Mac". Nunca remover caracteres em silêncio, como faz o `ascii_puro`.
  - `AskUserQuestion` e `ExitPlanMode` só geram alerta.
  - Os botões só funcionam 800 ms após a tela ser desenhada e depois que o dedo é solto. A placa também apaga o pedido vencido por conta própria.
- **UI:** tela de permissão — nova: projeto, ferramenta, comando completo, tempo restante, "+N" na fila e botões de pelo menos 90x50 px: "Negar" e "Aprovar" em lados opostos, "No Mac" no meio. Estados: pedido completo, pedido sem "Aprovar", enviado, vencido ou respondido no Mac.
- **Out of scope:** "permitir sempre", editar o comando, responder perguntas e contornar regras de negação.
- **Likely files:** `pocs/arduino/cyd_claude/cyd_claude.ino`, `pocs/arduino/cyd_claude/host/daemon.py`, `pocs/arduino/cyd_claude/host/gancho.py`, `pocs/arduino/cyd_claude/host/test_permissao.py`, `pocs/arduino/cyd_claude/README.md`
- **Done criteria:**
  - Testes verdes para `id` antigo, toque repetido, toque após o prazo, desconexão no meio, comando cortado e comando com caractere não ASCII, sem que nenhum produza `allow`. Com dois pedidos em fila, cada toque responde só ao pedido que está na tela.
  - Em cada ambiente liberado na Fase 1, "Aprovar" executa um `touch` em pasta de teste, "Negar" impede a execução e "No Mac" devolve o prompt em até 1 s.
  - Tirar o cabo durante um pedido devolve o controle ao Mac em até 2 s, sem executar o comando.
  - Responder no Mac limpa a tela em até 2 s, ou no prazo registrado em `NOTAS-HOOKS.md` se não houver sinal imediato.
- **Risk:** quem estiver perto da mesa pode ler e aprovar comandos, e um comando pode conter segredos. O daemon não grava comandos em registro.
- [ ] done

## Phase 5 — Iniciar com o Mac e diagnosticar

- **Goal:** usar a placa no dia a dia sem abrir o terminal.
- **Depends on:** Phase 4 (ou Phase 3, se a Fase 4 for cancelada)
- **Scope:**
  - LaunchAgent instalado e removido pelo `instalar.py`, com o daemon copiado para `~/Library/Application Support/cyd-claude/`.
  - `daemon.py --estado` mostra porta, placa, socket, hooks instalados e último evento, sem conteúdo de comandos.
  - `daemon.py --pausar` e `--retomar` liberam a serial para gravar firmware.
  - Registro com tamanho limitado e README com instalação, uso, gravação e remoção.
- **UI:** none — só instalação e diagnóstico no Mac.
- **Out of scope:** pacote de instalação, atualização automática e ícone na barra de menus.
- **Likely files:** `pocs/arduino/cyd_claude/host/instalar.py`, `pocs/arduino/cyd_claude/host/daemon.py`, `pocs/arduino/cyd_claude/host/test_instalar.py`, `pocs/arduino/cyd_claude/README.md`
- **Done criteria:**
  - Após sair e entrar na conta do Mac, a placa mostra dados em até 60 s sem comando manual.
  - Se o processo do daemon for encerrado, ele volta sozinho em até 15 s.
  - `--pausar` permite gravar o firmware e `--retomar` traz os dados de volta.
  - `--remover` deixa `settings.json` com os hooks anteriores e nenhum LaunchAgent do projeto.
- **Risk:** o macOS pode bloquear o acesso do LaunchAgent a `~/Documents`, e o medidor mostraria o nome da subpasta em vez do repositório. Testar e, se ocorrer, documentar a permissão. Instalar o LaunchAgent precisa do OK do usuário.
- [ ] done

## Open questions

- Nenhuma pendente. A viabilidade da Fase 4 é decidida pelo resultado da Fase 1.
