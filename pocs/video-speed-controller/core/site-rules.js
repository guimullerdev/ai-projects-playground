// Em quais sites a extensão atua.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});

  // O manifest já impede a injeção nestes endereços (exclude_matches); a lista
  // existe aqui para o popup explicar por que não há controle na aba.
  const ALWAYS_BLOCKED = ['mail.google.com', 'accounts.google.com'];

  function hostOf(url) {
    try {
      const { protocol, hostname } = new URL(url);
      return protocol === 'http:' || protocol === 'https:' ? normalize(hostname) : null;
    } catch {
      return null;
    }
  }

  function normalize(hostname) {
    return String(hostname || '').toLowerCase().replace(/^www\./, '');
  }

  function matches(host, rule) {
    return host === rule || host.endsWith(`.${rule}`);
  }

  function isAlwaysBlocked(hostname) {
    return ALWAYS_BLOCKED.some((rule) => matches(normalize(hostname), rule));
  }

  function isDisabled(hostname, disabledSites) {
    const host = normalize(hostname);
    const list = Array.isArray(disabledSites) ? disabledSites : [];
    return isAlwaysBlocked(host) || list.some((rule) => matches(host, rule));
  }

  function toggle(hostname, disabledSites, disabled) {
    const host = normalize(hostname);
    const others = (Array.isArray(disabledSites) ? disabledSites : []).filter((rule) => !matches(host, rule));
    return disabled ? [...others, host] : others;
  }

  function isYouTube(hostname) {
    return ['youtube.com', 'youtube-nocookie.com'].some((rule) => matches(normalize(hostname), rule));
  }

  VSC.siteRules = { ALWAYS_BLOCKED, hostOf, isAlwaysBlocked, isDisabled, toggle, isYouTube };
})(globalThis);
