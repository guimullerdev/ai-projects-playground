# Plan — Controle do Claude Code no CYD

> Goal: a placa na mesa avisa quando uma sessão do Claude Code termina ou espera resposta e permite aprovar ou negar permissões pelo toque, sem perder o medidor de uso.
> Desde a Fase 6, a placa também usa Wi-Fi e, da Fase 7 em diante, vira uma galeria de apps em que o painel do Claude é o primeiro.
> Out of scope: nuvem, mais de um Mac ou usuário, "permitir sempre", responder perguntas ou digitar prompts pela placa, app gráfico no Mac.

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

## Phase 6 — Wi-Fi

- **Goal:** usar a placa longe do Mac, em um powerbank.
- **Depends on:** Phase 3
- **Scope:** uso e avisos por TLS na rede local, configurados pelo cabo. Aprovações continuam só pelo cabo.
- **UI:** estado do Wi-Fi na tela de espera e aviso na aba APROVAR.
- **Out of scope:** aprovar por Wi-Fi e gravar firmware pela rede.
- **Likely files:** `pocs/arduino/cyd_claude/rede.h`, `pocs/arduino/cyd_claude/host/rede.py`, `pocs/arduino/cyd_claude/host/configurar_wifi.py`
- **Done criteria:** testes verdes; a placa conecta sem o cabo; toque e aviso chegam por Wi-Fi; uma hora no powerbank sem desligar.
- **Risk:** a senha do Wi-Fi fica na placa sem criptografia.
- [ ] done (falta conferir toque, aviso e uma hora no powerbank)

## Como funciona a galeria (Fases 7 a 11)

Há dois tipos de app, e a tela inicial mostra os dois do mesmo jeito:

| | Integrado | Instalado |
|---|---|---|
| Exemplos | Claude, Relógio, Ajustes | Clima e outros painéis |
| O que é | Código C++ no firmware, um arquivo por app | Um arquivo com nome, versão, ícone, cor e telas prontas |
| Instalar, atualizar ou remover | Gravar o firmware; na placa dá para ocultar o Relógio | Um comando no Mac, por cabo ou Wi-Fi, sem gravar |
| Pode fazer | Qualquer coisa | Mostrar textos, números, barras e listas, e ter botões que avisam o Mac |
| Sem o Mac | Funciona | Mostra o último dado, com a hora dele |

**Decisões**
- **Um app por vez.** Só o app aberto desenha e recebe toques. Avisos e conexão são do sistema e funcionam em qualquer tela.
- **Toque:** botões de pelo menos 90x60 px nas telas novas (o menu lateral atual, de 52 px, fica). Nada depende de arrastar, porque a tela resistiva erra muito.
- **Ícone:** 48x48 em uma cor, sobre o fundo colorido do app. Ocupa 288 bytes e é gerado de um PNG no Mac.
- **Espaço:** usar a divisão de memória `min_spiffs`, com 1,9 MB por firmware em vez de 1,25 MB. O firmware cai de 85% para 57% (63% com as Fases 7 a 11), e ainda cabem 128 KB de apps instalados e a gravação por Wi-Fi.
- **Recusa com motivo:** a placa sempre responde. O silêncio faz o daemon reenviar e reiniciar a placa.
- **Por Wi-Fi, só o que está em uma lista de permitidos**, nos dois sentidos.
- **Uma mensagem por app:** o Mac manda as telas prontas, então a placa guarda só o manifesto e o último dado. Não há envio em pedaços, exceto no firmware.
- **Segurança:** app instalado não executa código na placa. No Mac, os dados vêm de um script Python que o próprio usuário instala. Só o app Claude mostra e responde pedidos de permissão.

## Phase 7 — Tela inicial e navegação

- **Goal:** ligar a placa, ver a galeria, entrar no Claude e voltar.
- **Depends on:** Phase 6
- **Scope:**
  - Separar o `.ino` em sistema (tela, toque, mensagens, avisos) e apps. Cada app declara nome, versão, resumo, ícone, cor e as funções abrir, desenhar, tocar, passo e fechar.
  - Levar o painel atual para o app Claude sem mudar como ele funciona.
  - Tela inicial, tela de sistema e app Ajustes.
  - Lembrar o último app aberto e voltar a ele ao ligar.
  - Trocar a divisão de memória. A configuração do Wi-Fi deve sobreviver, porque a área dela não muda de lugar.
- **UI:**
  - Início — nova: barra com hora e conexão, 6 botões de 98x96 px. Com mais de 6 apps, o último botão vira "MAIS".
  - Claude — a área de hora e status vira o quarto botão, que abre a tela de sistema.
  - Sistema — nova, igual para todos os apps: nome, versão, resumo, conexão, último dado e os botões VOLTAR e INÍCIO.
  - Ajustes — novo: brilho, versão do sistema, Wi-Fi e espaço livre.
- **Out of scope:** apps instalados, notificação nova e gestos de arrastar.
- **Likely files:** `pocs/arduino/cyd_claude/cyd_claude.ino`, `sistema.h`, `app_claude.h`, `app_ajustes.h`, `icones.h` (na mesma pasta), `host/icone.py`
- **Done criteria:**
  - Compila com menos de 70% do espaço, e os testes do daemon passam sem mudança.
  - Na placa: 10 idas e voltas entre Início e Claude sem toque errado nem reinício, e a memória livre não diminui a cada volta.
  - USO, PROJETOS e APROVAR funcionam como antes, incluindo um SIM e um NAO reais pelo cabo.
  - O Wi-Fi volta sozinho depois da gravação.
- **Risk:** é a maior mudança do firmware. Mover primeiro, conferir na placa e só depois acrescentar telas.
- [ ] done — código pronto e gravado. Conferido na placa: 10 voltas por 6 telas sem reinício, memória variando menos de 1 KB, Wi-Fi e apps preservados ao reiniciar, 63% do espaço. Falta conferir pelo toque, com um SIM e um NAO reais.

## Phase 8 — Notificações e Relógio

- **Goal:** usar outro app sem perder um pedido do Claude.
- **Depends on:** Phase 7
- **Scope:**
  - App Relógio com hora grande e data. A hora vem do Mac ou, só com Wi-Fi, da internet (NTP).
  - Notificação do sistema por cima de qualquer app que não seja o Claude, com LED.
  - Pedido novo: ABRIR leva direto à aba APROVAR, e DEPOIS fecha. O ícone do Claude mostra o total pendente.
  - TERMINOU e PAROU: ERRO usam a mesma janela.
- **UI:** notificação — nova: título colorido, projeto, total e botões DEPOIS e ABRIR de 132x62 px. Por Wi-Fi, o texto é "Responda no Mac", porque não dá para aprovar pela placa.
- **Out of scope:** aprovar direto na notificação, som e histórico.
- **Likely files:** `notificacao.h`, `app_relogio.h`, `sistema.h`, `host/daemon.py`, `host/test_daemon.py`
- **Done criteria:**
  - Com o Relógio aberto, um pedido real aparece em até 2 s, e ABRIR mostra esse pedido.
  - DEPOIS não aprova nem nega, e o mesmo pedido não reaparece. Um pedido novo aparece.
  - Responder no Mac fecha a notificação em até 2 s.
  - Os botões ignoram toques nos primeiros 800 ms, para um toque destinado ao outro app não valer.
- **Risk:** muitas sessões gerariam janelas em sequência. Juntar em uma só, com o total.
- [ ] done — código pronto e gravado. Conferido com avisos simulados: abre em até 0,7 s, junta dois pedidos, fecha quando o Mac responde e não aparece dentro do Claude. Falta DEPOIS e ABRIR pelo toque.
- Limite: a aba APROVAR mostra os 3 pedidos mais antigos. Um quarto abre a janela, mas só entra na lista quando um deles é respondido.

## Phase 9 — Instalar apps pelo Mac

- **Goal:** acrescentar, atualizar e remover um painel sem gravar o firmware.
- **Depends on:** Phase 7
- **Scope:**
  - Formato do app: uma pasta em `pocs/arduino/apps/<nome>/` com `app.json`, `icone.png` e `dados.py`.
  - O `dados.py` devolve até 4 telas prontas, feitas dos blocos descritos em `UI.md`. O Mac valida tamanho e altura.
  - `host/apps.py` com `listar`, `instalar`, `atualizar`, `remover` e `testar`, falando com o daemon pelo socket dele.
  - A placa grava o manifesto em um arquivo temporário, relê, compara e só então troca. Limite: 10 apps.
  - O daemon roda o `dados.py` só do app aberto, em outro processo, por no máximo 20 s. Ele usa uma cópia em Application Support.
- **UI:** app instalado — novo: usa os blocos acima. Estados: sem dados, dado antigo com a hora e erro.
- **Out of scope:** código executado na placa, loja pela internet e apps de terceiros.
- **Likely files:** `app_painel.h`, `biblioteca.h`, `host/apps.py`, `host/daemon.py`, `host/test_apps.py`, `pocs/arduino/apps/mac/` (exemplo: bateria e disco do Mac)
- **Done criteria:**
  - Instalar, atualizar e remover o exemplo por cabo e por Wi-Fi, sem gravar o firmware e sem reiniciar.
  - Interromper uma instalação no meio mantém a versão anterior.
  - Testes para arquivo inválido, grande demais, sem espaço e `dados.py` travado ou com erro. Nenhum derruba o daemon nem atrasa avisos.
- **Risk:** o formato pode ficar curto para ideias novas. Começar pequeno e só criar um bloco quando um app precisar dele.
- [ ] done — código pronto e gravado. Conferido na placa pelo cabo: instalar, reinstalar, remover e recusar um app integrado. Falta repetir por Wi-Fi e cortar a energia durante uma instalação.

## Phase 10 — Aplicativos na placa e Clima

- **Goal:** gerenciar os apps pela própria placa e ter um segundo painel útil.
- **Depends on:** Phase 9
- **Scope:**
  - Tela Aplicativos em Ajustes: ver versão e tamanho, ocultar, mostrar e remover.
  - App Clima, com a cidade escolhida pelo usuário. O Mac busca a previsão em um serviço público sem chave.
- **UI:** Aplicativos — nova: um app por página, com ANTERIOR, PRÓXIMO, OCULTAR e REMOVER, que pede confirmação. Claude e Ajustes não podem ser ocultados.
- **Out of scope:** instalar app novo a partir da placa.
- **Likely files:** `app_ajustes.h`, `biblioteca.h`, `pocs/arduino/apps/clima/`
- **Done criteria:** ocultar, mostrar e remover valem depois de reiniciar; o Clima mostra a previsão e, sem internet, o último dado com a hora.
- **Risk:** o serviço de clima recebe a localização da cidade. Confirmar o serviço e a cidade com o usuário antes.
- [ ] done — código pronto e gravado. O Clima busca a previsão de São Paulo, escolhida como padrão pelo fuso do Mac. Falta remover e ocultar pelo toque.

## Phase 11 — Gravar o firmware por Wi-Fi (opcional)

- **Goal:** atualizar os apps integrados sem o cabo.
- **Depends on:** Phase 9 (usa a mesma fila de comandos)
- **Scope:** enviar o firmware pela conexão TLS existente, conferir o hash e voltar ao anterior se o novo não falar com o Mac.
- **UI:** "Atualizar o sistema?" com versão atual e nova, progresso e resultado. Só grava depois do toque.
- **Out of scope:** atualização automática.
- **Likely files:** `atualizacao.h`, `host/atualizar.py`, `host/daemon.py`
- **Done criteria:** atualizar por Wi-Fi; interromper no meio mantém o atual; um firmware de teste que não conecta volta sozinho ao anterior.
- **Risk:** um firmware que trava ao ligar pode exigir o cabo. Conferir antes se o bootloader atual permite voltar sozinho.
- [ ] done — código pronto e gravado, com testes no Mac para envio, recusa e volta ao anterior. O bootloader do core permite a volta automática. Falta a primeira atualização real, que precisa do toque.

## Phase 12 — Alertas do Mac

- **Goal:** a placa avisa quando a bateria, o disco ou o processador do Mac precisa de atenção, em qualquer app.
- **Depends on:** Phase 9
- **Scope:**
  - `host/vigias.py` decide os avisos sem depender da placa nem do daemon. O daemon lê o Mac a cada 60 s, em outra thread.
  - Regras: bateria fora da tomada em 20% ou menos, e de novo em 10% ou menos; disco com 90% ou mais em uso; carga média de 5 minutos maior ou igual ao número de núcleos.
  - Só a bateria em 10% ou menos usa `nivel` `erro`. Os outros usam `atencao`.
  - Um aviso por ocorrência. Ele volta a valer quando a situação melhora: tomada ligada ou bateria acima de 25%, disco abaixo de 88%, carga abaixo de 70% dos núcleos. O do processador também espera 30 minutos desde o anterior.
  - Se a situação se resolver, o aviso sai da tela sozinho. Vários avisos entram em fila, um por vez.
  - Contrato, também por Wi-Fi. Mac → placa: `{"tipo":"aviso","id":1,"n":3,"titulo":"Bateria fraca","texto":"18%, fora da tomada","nivel":"atencao","app":"mac"}`, com `nivel` `atencao` ou `erro`, `titulo` até 21 letras e `texto` até 22, sem acentos. `n` 0 limpa. Placa → Mac: `{"tipo":"dispensar_aviso","n":3}`.
  - A luz da tela pisca 3 vezes quando qualquer janela de notificação abre, porque o LED fica atrás da placa. Sem travar o toque, e volta ao brilho escolhido.
- **UI:** notificação — mesma janela, com título e texto do aviso, botões OK e ABRIR (abre o app Mac). Sem o app instalado, só OK. Aparece também dentro do Claude, menos quando um alerta ou pedido dele ocupa a tela inteira, ou na aba APROVAR com pedidos. Ordem: pedidos, avisos do Claude, avisos do Mac. O LED fica amarelo, a não ser que o Claude tenha um erro.
- **Out of scope:** som, mudar os limites pela placa e avisos de outros apps.
- **Likely files:** `host/vigias.py`, `host/test_vigias.py`, `host/daemon.py`, `host/test_daemon.py`, `host/test_rede.py`, `sistema.h`, `cyd_claude.ino`, `app_ajustes.h`, `base.h`, `README.md`, `UI.md` (em `pocs/arduino/cyd_claude/`)
- **Done criteria:**
  - `cd pocs/arduino/cyd_claude/host && python3 -m unittest` verde, com testes para cada limite, repetição, volta ao normal, fila, dispensar um `n` antigo e leitura que falha.
  - O firmware compila com `min_spiffs` abaixo de 70% e tem a versão 1.2.
  - Na placa, um aviso simulado abre a janela com o Relógio aberto e some quando é resolvido.
- **Risk:** aviso repetido demais perde o valor; por isso cada regra só volta a valer depois de melhorar.
- [ ] done — código pronto e gravado (versão 1.2). Conferido na placa com leituras simuladas: abre, troca de 18% para 9%, entra em fila, aparece dentro do Claude e fecha sozinho. Falta conferir OK e ABRIR pelo toque, a piscada e o aviso por Wi-Fi.

## Open questions

- Fase 10: confirmar a cidade do Clima (hoje, São Paulo).
