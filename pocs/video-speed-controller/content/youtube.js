// Tudo que depende do HTML do YouTube fica neste arquivo.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});

  const POLL_MS = 500;
  const METADATA_TIMEOUT_MS = 10000;

  function targetOf(event) {
    const target = event.composedPath()[0];
    return target instanceof Element ? target : null;
  }

  function isSpeedGesture(event) {
    if (event.type === 'keydown') return event.key === '>' || event.key === '<';
    if (event.type === 'pointermove' && event.buttons === 0) return false;
    return Boolean(targetOf(event)?.closest('.ytp-settings-menu, .ytp-popup'));
  }

  // Segurar o clique no vídeo (ou a barra de espaço) toca em 2x até soltar.
  function isHoldGesture(event) {
    if (event.type === 'keydown') return event.key === ' ';
    const target = targetOf(event);
    return Boolean(target?.closest('.html5-video-player')) && !target.closest('.ytp-chrome-bottom, .ytp-popup');
  }

  function isAdShowing(video) {
    const player = video ? video.closest('.html5-video-player') : null;
    return Boolean(player?.matches('.ad-showing, .ad-interrupting'));
  }

  function currentVideoId() {
    const url = new URL(location.href);
    if (url.pathname === '/watch') return url.searchParams.get('v');
    return url.pathname.match(/^\/(?:shorts|live)\/([\w-]+)/)?.[1] ?? null;
  }

  // O YouTube troca de vídeo sem recarregar a página: por alguns instantes o
  // endereço já é o novo e o canal na tela ainda é o antigo. Só confiamos no
  // canal quando a própria página diz que está mostrando o vídeo do endereço.
  function readMetadata(videoId) {
    const page = document.querySelector('ytd-watch-metadata');
    if (page?.getAttribute('video-id') !== videoId) return null;
    const links = [...page.querySelectorAll('ytd-video-owner-renderer a')];
    const channel = links.map((link) => link.textContent.trim()).find(Boolean);
    if (!channel) return null;
    return {
      videoId,
      title: page.querySelector('h1')?.textContent.trim() || '',
      channelId: channelIdFrom(links.map((link) => link.getAttribute('href') ?? '')) ?? `collab:${channel.toLowerCase()}`,
      channel,
    };
  }

  // Prefere /@nome a /channel/id. Vídeos em parceria ("A e B") não têm link de
  // canal; nesse caso o nome da parceria serve de identificador.
  function channelIdFrom(hrefs) {
    const href = hrefs.find((item) => item.startsWith('/@')) ?? hrefs.find((item) => item.startsWith('/channel/'));
    if (!href) return null;
    const id = href.match(/^\/(@[^/?]+|channel\/[^/?]+)/)?.[1];
    try {
      return decodeURIComponent(id).toLowerCase();
    } catch {
      return id ?? null;
    }
  }

  function watchYouTube({ onVideoChange, onAdChange, isTopFrame }) {
    let adShowing = false;
    let videoId;
    let pendingSince = 0;

    function checkAd() {
      const showing = [...document.querySelectorAll('.html5-video-player video')].some(isAdShowing);
      if (showing === adShowing) return;
      adShowing = showing;
      onAdChange(showing);
    }

    function checkVideo() {
      const id = currentVideoId();
      if (id !== videoId) {
        videoId = id;
        pendingSince = id ? Date.now() : 0;
        if (!id) onVideoChange(null);
      }
      if (!pendingSince) return;
      const metadata = readMetadata(id);
      if (metadata) {
        pendingSince = 0;
        onVideoChange(metadata);
      } else if (Date.now() - pendingSince > METADATA_TIMEOUT_MS) {
        pendingSince = 0;
        onVideoChange({ videoId: id, title: '', channelId: null, channel: '' });
      }
    }

    // A classe do player muda no instante em que o anúncio entra ou sai.
    const playerObserver = new MutationObserver(checkAd);
    const observed = new WeakSet();

    function check() {
      document.querySelectorAll('.html5-video-player').forEach((player) => {
        if (observed.has(player)) return;
        observed.add(player);
        playerObserver.observe(player, { attributes: true, attributeFilter: ['class'] });
      });
      checkAd();
      if (isTopFrame) checkVideo();
    }

    check();
    setInterval(check, POLL_MS);
  }

  VSC.youtube = { isSpeedGesture, isHoldGesture, isAdShowing, watchYouTube };
})(globalThis);
