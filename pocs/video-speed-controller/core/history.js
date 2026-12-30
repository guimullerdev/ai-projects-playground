// O que a extensão aprende: velocidade por canal e últimos vídeos vistos.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});
  const { clamp, DEFAULT_SPEED } = VSC.speed;

  const MAX_CHANNELS = 300;
  const MAX_RECENT = 50;

  function empty() {
    return { channels: {}, recent: [] };
  }

  function sanitize(data) {
    return {
      channels: data?.channels && typeof data.channels === 'object' ? data.channels : {},
      recent: Array.isArray(data?.recent) ? data.recent : [],
    };
  }

  function channelSpeed(data, channelId) {
    const channels = sanitize(data).channels;
    if (!channelId || !Object.hasOwn(channels, channelId)) return null;
    return clamp(channels[channelId].speed, null);
  }

  function learnChannel(data, video, speed, now) {
    const history = sanitize(data);
    if (!video?.channelId) return history;
    const channels = {
      ...history.channels,
      [video.channelId]: { name: video.channel || video.channelId, speed: clamp(speed), updatedAt: now },
    };
    const kept = Object.entries(channels)
      .sort(([, a], [, b]) => b.updatedAt - a.updatedAt)
      .slice(0, MAX_CHANNELS);
    return { ...history, channels: Object.fromEntries(kept) };
  }

  function recordVideo(data, video, speed, now) {
    const history = sanitize(data);
    if (!video?.videoId) return history;
    const { videoId, title = '', channelId = null, channel = '' } = video;
    const entry = { videoId, title, channelId, channel, speed: clamp(speed), seenAt: now };
    const others = history.recent.filter((item) => item.videoId !== videoId);
    return { ...history, recent: [entry, ...others].slice(0, MAX_RECENT) };
  }

  // Ordem: velocidade aprendida do canal > última escolha na aba > 1x.
  function resolveSpeed({ data, channelId, tabSpeed, rememberChannels = true }) {
    const learned = rememberChannels ? channelSpeed(data, channelId) : null;
    if (learned != null) return { speed: learned, source: 'channel' };
    const chosen = clamp(tabSpeed, null);
    if (chosen != null) return { speed: chosen, source: 'tab' };
    return { speed: DEFAULT_SPEED, source: 'default' };
  }

  VSC.history = { MAX_CHANNELS, MAX_RECENT, empty, sanitize, channelSpeed, learnChannel, recordVideo, resolveSpeed };
})(globalThis);
