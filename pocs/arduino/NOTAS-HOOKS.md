# Como os hooks do Claude Code se comportam

Medido em 26/12/2026 no app desktop, no terminal (2.1.308) e no modo não interativo (`claude -p`).
O hook de teste registrava os eventos e respondia conforme o nome do arquivo de um `touch`.

## Resultados

| Caso | App desktop | Terminal |
|---|---|---|
| Hook permite após 3 s | Executou (10:13:00 → 10:13:04) | Executou (10:05:26 → 10:05:30) |
| Hook nega após 3 s | Não executou (10:13:48 → 10:13:51) | Não executou (10:05:33 → 10:05:36) |
| Hook sai sem decisão | A janela esperou o usuário (10:13:07 → 10:13:09) | A janela esperou o usuário (10:05:38 → 10:06:09) |
| Limite do hook esgotado (5 s) | Nada executado 40 s depois (hook encerrado às 10:15:27) | Nada executado 36 s depois (hook encerrado às 10:15:30) |
| Usuário permite no Mac com o hook esperando | Executou na hora (10:13:10 → 10:13:11) | Executou (10:09:54 → 10:10:13) |
| Usuário recusa no Mac com o hook esperando | Não testado | Não executou, e o hook foi encerrado em 0,1 s (10:06:20) |

No modo não interativo, permitir, negar, sair sem decisão e esgotar o limite deram o mesmo resultado:
sem uma decisão explícita de permitir, nada executa.

## O que isso significa para o projeto

- **Vale a primeira resposta.** O hook que respondeu depois do usuário foi ignorado, inclusive ao negar
  um comando já permitido no Mac (10:09:46). Um toque atrasado na placa não muda nada.
- **Permitir no Mac não encerra o hook.** Ele segue rodando até o limite. O sinal para limpar a tela é o
  `PostToolUse` da mesma sessão, com o mesmo `tool_name` e `tool_input`.
- **`PostToolUse` só chega quando o comando termina.** Em comandos demorados já permitidos no Mac, o pedido
  continua na placa até lá, ou até vencer.
- **Recusar no Mac encerra o hook com SIGTERM** (visto no terminal). A conexão fechada é o sinal, porque
  não há `PostToolUse` nem `Stop`.
- **Limite esgotado também chega como SIGTERM.** O gancho não distingue os dois casos e deve sair sem decisão.
- **Depois do limite, a janela do Mac continua valendo.** No app desktop, o comando foi permitido minutos
  depois de o hook expirar e executou normalmente.
- **O comando recebido é o que executa.** Com o rtk, `PreToolUse` viu `ls ...` e `PermissionRequest` viu
  `rtk ls ...`, igual ao `PostToolUse`. A placa deve mostrar o texto do `PermissionRequest`.
- **`Notification`:** `permission_prompt` chega cerca de 6 s depois do pedido nos dois ambientes.
  `idle_prompt` chegou 60 s após o fim no terminal; para "terminou", usar `Stop`.
- **Hooks com `async: true`:** funcionou em `UserPromptSubmit`, mas o `Stop` não foi registrado no
  `claude -p`. Usar ganchos comuns e rápidos nos alertas.

## Decisão

- **Fase 4: seguir, no app desktop e no terminal.** A janela do Mac continua respondível durante a espera.
- **Tempo de espera:** 300 s para a resposta da placa, com `timeout` de 310 s no hook. Como a janela não
  trava, não há motivo para um limite curto. O daemon libera o gancho antes disso ao receber `PostToolUse`,
  `Stop` ou `UserPromptSubmit` da mesma sessão.
- **Mudança em 2026-12-26:** com a lista de pedidos, a espera passou para 24 h (`timeout` de 86410 s no hook).
  Falta confirmar na prática uma espera acima do padrão de 600 s.
- **Testar na Fase 4:** recusar pelo Mac no app desktop e dois pedidos ao mesmo tempo na mesma sessão.
