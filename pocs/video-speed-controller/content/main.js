// Liga as peças: configurações, atalhos, mensagens e YouTube.
(function () {
  const { STEP, DEFAULT_SPEED } = VSC.speed;
  const { clampAdSpeed, adSpeedAt, DEFAULT_AD_SPEED } = VSC.adCurve;
  const { isDisabled, isYouTube } = VSC.siteRules;
  const { send } = VSC.bridge;

  const AD_CURVE_TICK_MS = 500;
  const onYouTube = isYouTube(location.hostname);
  // Num iframe, o site que vale para o liga/desliga é o da aba.
  const siteHost = window === window.top ? location.hostname : topHostname();
  const settings = { adSpeed: DEFAULT_AD_SPEED, autoAdSpeedEnabled: true, disabledSites: [] };

  const origin = crypto.getRandomValues(new Uint32Array(2)).join('-');

  let currentVideo = null;
  let adShowing = false;
  let adTimer = null;
  let enabled = false;

  function topHostname() {
    const origins = location.ancestorOrigins;
    try {
      return new URL(origins[origins.length - 1]).hostname;
    } catch {
      return location.hostname;
    }
  }

  const controller = VSC.createVideoController({
    // Fora do YouTube não sabemos qual menu é o de velocidade: vale qualquer
    // interação recente da pessoa com a página.
    isSpeedGesture: onYouTube
      ? VSC.youtube.isSpeedGesture
      : (event) => event.type !== 'pointermove' || event.buttons !== 0,
    isHoldGesture: onYouTube ? VSC.youtube.isHoldGesture : () => false,
    onUserSpeed: setSpeed,
  });

  function setSpeed(speed) {
    controller.setSpeed(speed, { showBadge: true });
    send({ type: 'vsc-set-speed', speed: controller.getSpeed(), origin });
  }

  function reportVideo() {
    if (enabled) send({ type: 'vsc-video-changed', video: currentVideo });
  }

  function updateAdMode() {
    clearInterval(adTimer);
    if (!enabled || !adShowing || !settings.autoAdSpeedEnabled) {
      controller.setAdSpeed(null);
      return;
    }
    controller.setAdSpeed((video) =>
      VSC.youtube.isAdShowing(video)
        ? adSpeedAt(video.currentTime, video.duration, settings.adSpeed)
        : controller.getSpeed(),
    );
    adTimer = setInterval(controller.refresh, AD_CURVE_TICK_MS);
  }

  function applySettings(values) {
    if ('adSpeed' in values) settings.adSpeed = clampAdSpeed(values.adSpeed);
    if ('autoAdSpeedEnabled' in values) settings.autoAdSpeedEnabled = values.autoAdSpeedEnabled !== false;
    if ('disabledSites' in values) settings.disabledSites = values.disabledSites ?? [];
    const wasEnabled = enabled;
    enabled = !isDisabled(siteHost, settings.disabledSites);
    controller.setEnabled(enabled);
    updateAdMode();
    if (enabled && !wasEnabled && currentVideo) reportVideo();
  }

  function isTyping(event) {
    // composedPath()[0] é o elemento real mesmo dentro de Shadow DOM.
    const target = event.composedPath()[0];
    return Boolean(target?.matches?.('input, textarea, select') || target?.isContentEditable);
  }

  const shortcuts = {
    s: () => controller.getSpeed() - STEP,
    d: () => controller.getSpeed() + STEP,
    r: () => DEFAULT_SPEED,
  };

  document.addEventListener('keydown', (event) => {
    if (!enabled || event.altKey || event.ctrlKey || event.metaKey) return;
    if (isTyping(event) || !controller.hasVideo()) return;
    const key = event.key?.toLowerCase();
    if (Object.hasOwn(shortcuts, key)) setSpeed(shortcuts[key]());
  });

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area !== 'sync') return;
    applySettings(Object.fromEntries(Object.entries(changes).map(([key, change]) => [key, change.newValue])));
  });

  chrome.runtime.onMessage.addListener((message) => {
    if (message?.type === 'vsc-apply-speed' && message.origin !== origin) controller.setSpeed(message.speed);
  });

  async function start() {
    const [stored, state] = await Promise.all([
      chrome.storage.sync.get(Object.keys(settings)),
      send({ type: 'vsc-get-state' }),
    ]);
    controller.setSpeed(state?.speed);
    applySettings(stored);
    if (!onYouTube) return;
    VSC.youtube.watchYouTube({
      isTopFrame: window === window.top,
      onAdChange(showing) {
        adShowing = showing;
        updateAdMode();
      },
      onVideoChange(video) {
        currentVideo = video;
        reportVideo();
      },
    });
  }

  start();
})();
