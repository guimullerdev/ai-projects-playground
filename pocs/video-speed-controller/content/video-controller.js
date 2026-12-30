// Aplica e mantém a velocidade nos <video> da página.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});
  const { clamp, format, same, DEFAULT_SPEED } = VSC.speed;
  const { decide, createFightGuard } = VSC.ratePolicy;

  const WATCHDOG_MS = 1000;
  const BADGE_MS = 1000;

  // isSpeedGesture(event): o evento indica que a pessoa mexeu na velocidade do player?
  // isHoldGesture(event): é um "segurar para acelerar" temporário do player?
  function createVideoController({ isSpeedGesture, isHoldGesture, onUserSpeed }) {
    const tracked = new Map();
    let enabled = false;
    let speed = DEFAULT_SPEED;
    let getAdSpeed = null; // função (video) => velocidade enquanto há anúncio
    let lastGestureAt = -Infinity;
    let holding = false;

    function expectedFor(video) {
      return getAdSpeed ? getAdSpeed(video) : speed;
    }

    function flash(state) {
      state.badge.classList.add('vsc-visible');
      clearTimeout(state.badgeTimer);
      state.badgeTimer = setTimeout(() => state.badge.classList.remove('vsc-visible'), BADGE_MS);
    }

    function apply(video, { showBadge = false } = {}) {
      const state = tracked.get(video);
      if (!enabled || !state) return;
      const expected = expectedFor(video);
      const changed = !same(video.playbackRate, expected);
      if (changed) {
        try {
          video.playbackRate = expected;
        } catch {
          return; // velocidade não suportada por este player
        }
      }
      state.badge.textContent = getAdSpeed ? `${format(expected)} (anúncio)` : format(expected);
      if (showBadge || (changed && !getAdSpeed)) flash(state);
    }

    function applyAll(options) {
      tracked.forEach((_, video) => apply(video, options));
    }

    function onRateChange(video, state) {
      if (!enabled) return;
      const now = Date.now();
      const action = decide({
        actual: video.playbackRate,
        expected: expectedFor(video),
        now,
        lastGestureAt,
        lastLoadAt: state.lastLoadAt,
        adActive: Boolean(getAdSpeed),
        holding,
      });
      if (action === 'adopt') onUserSpeed(clamp(video.playbackRate));
      if (action === 'reapply' && state.guard.allow(now)) apply(video);
    }

    function createBadge(video) {
      const badge = document.createElement('div');
      badge.className = 'vsc-badge';
      const host = video.parentElement;
      if (host) {
        if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
        host.classList.add('vsc-host');
        host.appendChild(badge);
      }
      return badge;
    }

    function track(video) {
      if (tracked.has(video)) return;
      const abort = new AbortController();
      const state = { badge: createBadge(video), badgeTimer: null, lastLoadAt: -Infinity, guard: createFightGuard(), abort };
      tracked.set(video, state);
      const options = { signal: abort.signal };
      video.addEventListener('loadstart', () => (state.lastLoadAt = Date.now()), options);
      ['loadstart', 'loadedmetadata', 'canplay', 'play', 'playing'].forEach((name) => {
        video.addEventListener(name, () => !holding && apply(video), options);
      });
      video.addEventListener('ratechange', () => onRateChange(video, state), options);
      apply(video);
    }

    function untrack(video) {
      const state = tracked.get(video);
      state.abort.abort();
      clearTimeout(state.badgeTimer);
      state.badge.remove();
      tracked.delete(video);
    }

    function scan(node) {
      if (!enabled) return;
      if (node.tagName === 'VIDEO') track(node);
      else node.querySelectorAll?.('video').forEach(track);
    }

    const observer = new MutationObserver((mutations) => {
      mutations.forEach((mutation) => mutation.addedNodes.forEach(scan));
    });

    function noteGesture(event) {
      if (event.isTrusted && isSpeedGesture(event)) lastGestureAt = Date.now();
    }

    function startHold(event) {
      if (event.isTrusted && isHoldGesture(event)) holding = true;
    }

    function endHold(event) {
      // blur de um elemento qualquer também passa aqui; só interessa o da janela.
      if (!holding || (event.type === 'blur' && event.target !== root)) return;
      holding = false;
      // O player restaura a velocidade dele ao soltar; conferimos em seguida.
      setTimeout(() => applyAll(), 50);
    }

    ['pointerdown', 'pointerup', 'pointermove', 'click', 'keydown', 'input'].forEach((name) => {
      root.addEventListener(name, noteGesture, { capture: true, passive: true });
    });
    ['pointerdown', 'keydown'].forEach((name) => root.addEventListener(name, startHold, true));
    ['pointerup', 'pointercancel', 'keyup', 'blur'].forEach((name) => root.addEventListener(name, endHold, true));

    // Rede de segurança: nem todo player avisa quando troca a velocidade, e
    // vídeos removidos da página precisam ser esquecidos.
    setInterval(() => {
      if (!enabled) return;
      tracked.forEach((_, video) => {
        if (!video.isConnected) untrack(video);
        else if (!holding) apply(video);
      });
    }, WATCHDOG_MS);

    return {
      hasVideo: () => tracked.size > 0,
      getSpeed: () => speed,
      refresh: () => applyAll(),
      setSpeed(value, options) {
        speed = clamp(value, speed);
        applyAll(options);
      },
      setAdSpeed(fn) {
        getAdSpeed = fn;
        applyAll();
      },
      setEnabled(value) {
        if (enabled === value) return;
        if (value) {
          enabled = true;
          observer.observe(document.documentElement, { childList: true, subtree: true });
          scan(document);
          return;
        }
        observer.disconnect();
        enabled = false;
        [...tracked.keys()].forEach((video) => {
          untrack(video);
          video.playbackRate = DEFAULT_SPEED;
        });
      },
    };
  }

  VSC.createVideoController = createVideoController;
})(globalThis);
