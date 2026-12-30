const { DEFAULT_SPEED, STEP, clamp, format } = VSC.speed;
const { hostOf, isAlwaysBlocked, isDisabled, toggle } = VSC.siteRules;
const history = VSC.history;

const MAX_LISTED = 10;
const element = (id) => document.getElementById(id);

const speedDisplay = element('speedDisplay');
const speedSlider = element('speedSlider');
const siteToggle = element('siteToggle');
const adToggle = element('autoAdSpeedToggle');
const adSelect = element('adSpeedSelect');
const rememberToggle = element('rememberToggle');

let tabId = null;
let host = null;
let speed = DEFAULT_SPEED;

function renderSpeed(value) {
  speed = clamp(value);
  speedDisplay.textContent = `${speed.toFixed(2)}x`;
  speedSlider.value = speed;
}

function renderContext({ source, video } = {}) {
  const texts = { channel: 'Velocidade salva deste canal', tab: 'Escolhida nesta aba' };
  element('context').textContent = [video?.channel, texts[source]].filter(Boolean).join(' · ');
}

function renderSite(disabledSites) {
  const blocked = host == null || isAlwaysBlocked(host);
  const active = !blocked && !isDisabled(host, disabledSites);
  siteToggle.checked = active;
  siteToggle.disabled = blocked;
  element('siteLabel').textContent = blocked ? 'Não funciona nesta página' : `Ativa em ${host}`;
  document
    .querySelectorAll('.slider-row button, .slider-row input, .presets button, .reset')
    .forEach((control) => (control.disabled = !active));
}

function renderList(id, rows) {
  const items = rows.map(([label, value]) => {
    const item = document.createElement('li');
    [label, format(value)].forEach((text) => {
      const span = document.createElement('span');
      span.textContent = text;
      item.append(span);
    });
    item.title = label;
    return item;
  });
  if (!items.length) {
    const item = document.createElement('li');
    item.textContent = 'Nada salvo ainda';
    items.push(item);
  }
  element(id).replaceChildren(...items);
}

function renderHistory(stored) {
  const { channels, recent } = history.sanitize(stored);
  const sorted = Object.values(channels).sort((a, b) => b.updatedAt - a.updatedAt);
  renderList('channelList', sorted.slice(0, MAX_LISTED).map((item) => [item.name, item.speed]));
  renderList('recentList', recent.slice(0, MAX_LISTED).map((item) => [item.title || item.videoId, item.speed]));
}

function setSpeed(value) {
  if (tabId == null) return;
  renderSpeed(value);
  chrome.runtime.sendMessage({ type: 'vsc-set-speed', tabId, speed });
}

async function start() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  tabId = tab?.id ?? null;
  host = hostOf(tab?.url);

  const settings = await chrome.storage.sync.get(['adSpeed', 'autoAdSpeedEnabled', 'rememberChannels', 'disabledSites']);
  adToggle.checked = settings.autoAdSpeedEnabled !== false;
  adSelect.value = VSC.adCurve.clampAdSpeed(settings.adSpeed) < 2.5 ? '2' : '3';
  rememberToggle.checked = settings.rememberChannels !== false;
  renderSite(settings.disabledSites);
  renderHistory((await chrome.storage.local.get('history')).history);

  if (tabId == null) return;
  const state = await chrome.runtime.sendMessage({ type: 'vsc-get-state', tabId });
  renderSpeed(state?.speed);
  renderContext(state);
}

// Mantém o popup atualizado se algo mudar enquanto ele está aberto.
chrome.storage.onChanged.addListener((changes, area) => {
  const state = changes[`tab_${tabId}`]?.newValue;
  if (area === 'session' && state) {
    renderSpeed(state.speed);
    renderContext(state);
  }
  if (area === 'local' && changes.history) renderHistory(changes.history.newValue);
  if (area === 'sync' && changes.disabledSites) renderSite(changes.disabledSites.newValue);
});

siteToggle.addEventListener('change', async () => {
  const { disabledSites } = await chrome.storage.sync.get('disabledSites');
  chrome.storage.sync.set({ disabledSites: toggle(host, disabledSites, !siteToggle.checked) });
});
adToggle.addEventListener('change', () => chrome.storage.sync.set({ autoAdSpeedEnabled: adToggle.checked }));
adSelect.addEventListener('change', () => chrome.storage.sync.set({ adSpeed: Number(adSelect.value) }));
rememberToggle.addEventListener('change', () => chrome.storage.sync.set({ rememberChannels: rememberToggle.checked }));
element('clearBtn').addEventListener('click', () => chrome.runtime.sendMessage({ type: 'vsc-clear-history', tabId }));

speedSlider.addEventListener('input', () => setSpeed(speedSlider.value));
element('decreaseBtn').addEventListener('click', () => setSpeed(speed - STEP));
element('increaseBtn').addEventListener('click', () => setSpeed(speed + STEP));
element('resetBtn').addEventListener('click', () => setSpeed(DEFAULT_SPEED));
element('presets').addEventListener('click', (event) => {
  const button = event.target.closest('button[data-speed]');
  if (button) setSpeed(button.dataset.speed);
});

start();
