// Regras puras de velocidade. Os arquivos de core/ não tocam no DOM nem em
// chrome.*, por isso rodam no content script, no background, no popup e no Node.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});

  const DEFAULT_SPEED = 1;
  const STEP = 0.1;
  const MIN_SPEED = 0.1;
  const MAX_SPEED = 16;

  function round(value) {
    return Math.round(value * 100) / 100;
  }

  // Valor inválido (NaN, undefined, texto) vira o fallback: atribuir NaN a
  // playbackRate lança exceção e derrubaria o resto do script.
  function clamp(value, fallback = DEFAULT_SPEED) {
    const number = typeof value === 'string' && value.trim() === '' ? NaN : Number(value ?? NaN);
    if (!Number.isFinite(number)) return fallback;
    return round(Math.min(MAX_SPEED, Math.max(MIN_SPEED, number)));
  }

  function format(speed) {
    return `${clamp(speed).toFixed(2).replace(/\.?0+$/, '')}x`;
  }

  function same(a, b) {
    return Math.abs(a - b) < 0.005;
  }

  VSC.speed = { DEFAULT_SPEED, STEP, MIN_SPEED, MAX_SPEED, round, clamp, format, same };
})(globalThis);
