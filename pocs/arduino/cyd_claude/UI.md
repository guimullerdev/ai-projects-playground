# Guia de interface do CYD

Regras para as telas da placa ESP32-2432S028: 320x240 pixels, 2,8 polegadas, toque resistivo. Vale para os
apps integrados e para os instalados.

## Princípios

1. **Dedo grande, toque ruim.** Botões novos têm pelo menos 90x60 px. Nada depende de arrastar, segurar ou tocar
   duas vezes rápido.
2. **O mesmo gesto no mesmo lugar.** O canto de baixo à esquerda sempre abre a tela Sistema, em qualquer app.
3. **Sair é sempre possível.** De qualquer app, são dois toques até o Início.
4. **Dado velho não finge ser novo.** Sem conexão, o ponto fica vermelho e o app mostra a hora do último dado.
5. **Nada importante com um toque acidental.** Botões de decisão ignoram toques nos primeiros 800 ms.

## Mapa de navegação

```
Início ──toca no ícone──▶ App ──canto de baixo──▶ Sistema ──INÍCIO──▶ Início
                           ▲                         │
                           └────────VOLTAR───────────┘
Qualquer app ──chega um aviso──▶ Notificação ──ABRIR──▶ Claude, ou app Mac se o aviso for do Mac
                                      └──DEPOIS ou OK──▶ continua onde estava
```

Ao ligar, a placa volta ao último app aberto.

## Áreas da tela

| Área | Posição (x, y, largura, altura) | Uso |
|---|---|---|
| Menu lateral | 0, 0, 52, 186 | Até 3 botões de 52x62 px do app |
| Botão de status | 0, 186, 52, 54 | Conexão e hora; abre a tela Sistema |
| Conteúdo | 62, 0, 252, 240 | Tudo do app |

Início, Sistema e a notificação usam a tela inteira.

## Telas

### Início
- Barra de 30 px com a hora, o ponto de conexão e o meio usado: `USB`, `Wi-Fi` ou `sem Mac`.
- Grade de 3x2 com botões de 98x96 px: ícone de 48x48 px e nome de até 8 letras.
- Com mais de 6 apps, a página mostra 5 e o último botão vira **MAIS**, que passa para a próxima.
- O ícone do Claude mostra um círculo amarelo com o total de pedidos pendentes.

### Sistema
- Nome e versão do app, resumo de até 2 linhas, conexão, último dado e versão do sistema.
- Dois botões de 148x68 px: **VOLTAR** à esquerda e **INÍCIO** à direita.

### Notificação
- Janela com título colorido, projeto, detalhe e dois botões de 132x62 px.

| Situação | Título | Cor | Esquerda | Direita |
|---|---|---|---|---|
| Pedido pelo cabo | Claude pede aprovação | Amarelo | DEPOIS | ABRIR (aba APROVAR) |
| Sessão esperando, sem como aprovar na placa | Responda no Mac | Amarelo | DEPOIS | ABRIR |
| Sessão terminou | Terminou | Verde | OK | ABRIR |
| Erro da API | Parou: erro | Vermelho | OK | ABRIR |
| Aviso do Mac (atenção) | Nome do aviso, como `Bateria fraca` | Amarelo | OK | ABRIR (app Mac) |
| Aviso do Mac (erro) | Nome do aviso, como `Bateria no fim` | Vermelho | OK | ABRIR (app Mac) |

- **DEPOIS** só esconde: não aprova, não nega, e o mesmo pedido não volta a aparecer.
- Dentro do Claude, os avisos do Claude não abrem janela: a própria tela dele mostra o aviso. Os avisos do Mac
  abrem janela também dentro do Claude, menos quando um aviso ou pedido dele ocupa a tela inteira, ou quando a aba
  APROVAR tem pedidos na lista.
- Ordem, quando vários aparecem: pedidos, avisos do Claude e, por último, avisos do Mac. Os avisos do Mac entram
  em fila, um por vez.
- Sem o app Mac instalado, o aviso do Mac tem só OK.
- A luz da tela pisca 3 vezes quando qualquer janela abre, porque o LED fica atrás da placa.

### Painel de app instalado
- No menu lateral, setas para a tela anterior e a próxima, e a posição (`1/3`) no meio.
- Conteúdo em blocos empilhados de cima para baixo. A soma das alturas não pode passar de 232 px.

| Bloco | Altura | Conteúdo |
|---|---|---|
| `titulo` | 30 | Nome da tela, até 20 letras |
| `texto` | 22 | Uma linha, até 21 letras |
| `numero` | 46 | Valor em destaque, até 9 letras |
| `linha` | 26 | Rótulo à esquerda e valor à direita |
| `barra` | 42 | Rótulo, valor e barra de 0 a 100 |
| `grafico` | 110 | Até 7 colunas com rótulo e valor |
| `botao` | 64 | Pede uma ação ao Mac |

Estados: **sem dados** ("Aguardando o Mac..."), **dado antigo** (rodapé "Dados de 10:42") e **erro**
(mensagem curta, mantendo os últimos dados).

## Cores

Paleta do Tailwind CSS v3, com tons escuros o bastante para ler sobre branco.

| Nome | Cor | Uso |
|---|---|---|
| Fundo | `#FFFFFF` | Todas as telas |
| Texto | `#1C1917` | Texto principal |
| Cinza | `#57534E` | Rótulos e texto de apoio |
| Painel | `#D6D3D1` | Botões neutros, barras de fundo, linhas |
| Laranja | `#C2410C` | Destaque, seleção e o app Claude |
| Verde | `#15803D` | Conectado, aprovar, terminou |
| Vermelho | `#B91C1C` | Sem conexão, negar, remover, erro |
| Amarelo | `#FBBF24` | Pede atenção; o texto em cima é sempre escuro |

- A cor de um app precisa ter contraste de pelo menos 4,5:1 com branco. O instalador recusa as mais claras.
- Cor nunca é o único sinal: sempre há um texto ou número junto.

## Texto

- A fonte da tela não tem acentos: na placa, `Relógio` aparece como `Relogio`.
- Tamanhos: 1 (6x8 px) só para detalhes, 2 (12x16 px) para leitura, e a fonte suave para títulos e números.
- Botões usam uma palavra, em maiúsculas, com o verbo da ação: `ABRIR`, `NEGAR`, `REMOVER`.

## Ícones

- 48x48 px, uma cor, desenhados em branco sobre a cor do app. Traços de pelo menos 4 px.
- A origem é um PNG com fundo transparente, convertido no Mac por `host/icone.py`.
- Sem texto dentro do ícone: o nome já aparece embaixo.

## LED

| Cor | Significado |
|---|---|
| Amarelo | Há um pedido ou uma sessão esperando você |
| Vermelho | Uma sessão parou por erro do Claude |
| Amarelo | Há um aviso do Mac |
| Verde | Uma sessão terminou |
| Apagado | Nada pendente |

Vale a primeira linha que se aplica, de cima para baixo. O LED vale em qualquer app e só apaga quando o aviso é resolvido, não quando você toca em DEPOIS.

## Antes de publicar uma tela

- [ ] Cada botão novo tem pelo menos 90x60 px e 4 px de distância do vizinho.
- [ ] O canto de baixo à esquerda abre a tela Sistema.
- [ ] Estados sem dados, dado antigo e erro foram vistos na placa.
- [ ] Textos longos são cortados com `~`, sem passar da borda.
- [ ] Uma notificação por cima dela abre e fecha sem deixar restos na tela.
