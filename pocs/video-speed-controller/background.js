importScripts('core/speed.js', 'core/history.js');

const { clamp } = VSC.speed;
const history = VSC.history;
const HISTORY_KEY = 'history';

function tabKey(tabId) {
  return `tab_${tabId}`;
}

async function readTab(tabId) {
  const key = tabKey(tabId);
  return (await chrome.storage.session.get(key))[key] ?? {};
}

async function readHistory() {
  return history.sanitize((await chrome.storage.local.get(HISTORY_KEY))[HISTORY_KEY]);
}

async function remembersChannels() {
  const { rememberChannels } = await chrome.storage.sync.get('rememberChannels');
  return rememberChannels !== false;
}

// Todos os frames da aba recebem, inclusive iframes com vídeo. O frame de origem
// ignora o próprio eco (origin): com toques rápidos ele já está numa velocidade
// mais nova que a da mensagem.
function broadcast(tabId, speed, origin = null) {
  chrome.tabs.sendMessage(tabId, { type: 'vsc-apply-speed', speed, origin }).catch(() => {});
}

async function getState(tabId) {
  const tab = await readTab(tabId);
  return { speed: clamp(tab.speed), source: tab.source ?? 'default', video: tab.video ?? null };
}

async function setSpeed(tabId, value, origin) {
  const speed = clamp(value);
  const tab = await readTab(tabId);
  await chrome.storage.session.set({
    [tabKey(tabId)]: { ...tab, speed, tabSpeed: speed, source: 'tab' },
  });
  broadcast(tabId, speed, origin);

  if (tab.video && !tab.incognito && (await remembersChannels())) {
    const now = Date.now();
    const learned = history.learnChannel(await readHistory(), tab.video, speed, now);
    await chrome.storage.local.set({ [HISTORY_KEY]: history.recordVideo(learned, tab.video, speed, now) });
  }
  return { speed };
}

async function changeVideo(tabId, video, incognito) {
  const tab = await readTab(tabId);
  if (!video) {
    // Saiu da página de vídeo: a escolha da aba volta a valer.
    const { speed, source } = history.resolveSpeed({ tabSpeed: tab.tabSpeed });
    await chrome.storage.session.set({ [tabKey(tabId)]: { ...tab, speed, source, video: null } });
    broadcast(tabId, speed);
    return { speed };
  }

  const rememberChannels = await remembersChannels();
  const data = await readHistory();
  const { speed, source } = history.resolveSpeed({
    data,
    channelId: video.channelId,
    tabSpeed: tab.tabSpeed,
    rememberChannels,
  });
  await chrome.storage.session.set({ [tabKey(tabId)]: { ...tab, speed, source, video, incognito } });
  // Aba anônima usa o que já foi aprendido, mas não grava nada em disco.
  if (rememberChannels && !incognito) {
    await chrome.storage.local.set({ [HISTORY_KEY]: history.recordVideo(data, video, speed, Date.now()) });
  }
  broadcast(tabId, speed);
  return { speed };
}

// Uma operação por vez: arrastar o slider dispara várias gravações seguidas, e
// ler-alterar-gravar em paralelo perderia dados.
let queue = Promise.resolve();
function enqueue(task) {
  const result = queue.then(task);
  queue = result.catch(() => {});
  return result;
}

const handlers = {
  'vsc-get-state': (tabId) => getState(tabId),
  'vsc-set-speed': (tabId, message) => setSpeed(tabId, message.speed, message.origin),
  'vsc-video-changed': (tabId, message, sender) => changeVideo(tabId, message.video, Boolean(sender.tab?.incognito)),
  'vsc-clear-history': () => chrome.storage.local.remove(HISTORY_KEY),
};

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  const handler = Object.hasOwn(handlers, message?.type) ? handlers[message.type] : null;
  const tabId = message?.tabId ?? sender.tab?.id;
  if (!handler || tabId == null) return;
  enqueue(() => handler(tabId, message, sender)).then(
    (response) => sendResponse(response ?? {}),
    () => sendResponse({ error: true }),
  );
  return true;
});

chrome.tabs.onRemoved.addListener((tabId) => {
  enqueue(() => chrome.storage.session.remove(tabKey(tabId)));
});
