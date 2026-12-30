# Video Speed Controller

Extensão de navegador (Manifest V3) para controlar a velocidade de reprodução de qualquer `<video>` na página.

## Funcionalidades

- Detecta automaticamente vídeos na página (inclusive os que aparecem depois, via `MutationObserver`).
- Badge com a velocidade atual sobre o vídeo, exibido ao passar o mouse ou ao alterar a velocidade.
- Atalhos de teclado (funcionam com foco na página, exceto em campos de texto):
  - `S` — diminui a velocidade em 0.1x
  - `D` — aumenta a velocidade em 0.1x
  - `R` — restaura para 1x
- Popup da extensão com slider, presets (0.5x a 4x) e botão de reset.
- **Velocidade independente por aba**: cada aba mantém sua própria velocidade (guardada pelo service worker via `chrome.storage.session`, indexada por `tabId`). Ao fechar a aba, essa entrada é removida.
- **Velocidade por canal (YouTube)**: a última velocidade escolhida em um canal é salva e reaplicada nos próximos vídeos dele, em qualquer aba. Ordem de prioridade: canal > escolha feita na aba > 1x. Pode ser desligado no popup.
- **Histórico local**: até 300 canais e os 50 últimos vídeos (título, canal, velocidade), em `chrome.storage.local`. Nada sai do navegador, abas anônimas não são gravadas e o popup tem o botão "Apagar tudo".
- **Aceleração em anúncios do YouTube**: rápido no começo, médio no meio e rápido no fim, com transição suave e teto de 2x ou 3x. Pode ser desativada no popup. Não há garantia de que o YouTube não bloqueie.
- **Liga/desliga por site** no popup. Gmail e a página de login do Google ficam sempre de fora: a extensão nem é carregada neles.

## Quando o site muda a velocidade

O YouTube volta o vídeo para 1x em vários momentos. `core/rate-policy.js` decide o que fazer:

- a pessoa acabou de usar o menu de velocidade do player (ou `<` / `>`): o novo valor é adotado e salvo;
- a pessoa está segurando o clique ou a barra de espaço (2x temporário do YouTube): não interfere;
- qualquer outro caso: foi o site, e a velocidade escolhida é reaplicada. Se o site insistir demais, a extensão espera a próxima verificação, feita a cada 1s.

## Como instalar (modo desenvolvedor)

1. Abra `chrome://extensions` (ou `edge://extensions`).
2. Ative o "Modo do desenvolvedor".
3. Clique em "Carregar sem compactação" e selecione a pasta `pocs/video-speed-controller`.
4. Abra qualquer página com vídeo (YouTube, Netflix, etc.) e use os atalhos `S`/`D`/`R` ou o popup da extensão.

Depois de atualizar o código, clique em recarregar em `chrome://extensions` e **recarregue as abas abertas**: elas continuam com o script antigo até isso.

## Estrutura

- `core/`: regras puras, sem DOM nem `chrome.*` (velocidade, curva do anúncio, política de reset, regras de site, histórico).
- `content/video-controller.js`: aplica e mantém a velocidade nos vídeos e desenha o badge.
- `content/youtube.js`: tudo que depende do HTML do YouTube (anúncio, canal, menu).
- `content/main.js`: liga configurações, atalhos e mensagens; `content/bridge.js` fala com o background.
- `background.js`: único dono do estado das abas (`storage.session`) e do histórico (`storage.local`), com uma gravação por vez.
- `popup.*`: controle rápido, liga/desliga por site e histórico.

## Testes

```bash
node --test tests/*.test.js
```
