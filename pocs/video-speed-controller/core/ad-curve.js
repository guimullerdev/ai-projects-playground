// Velocidade durante anúncios: rápido no começo, médio no meio, rápido no fim,
// com transições suaves em vez de saltos aleatórios.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});
  const { clamp } = VSC.speed;

  const MIN_AD_SPEED = 1;
  const MAX_AD_SPEED = 3;
  const DEFAULT_AD_SPEED = 3;
  const MIDDLE_RATIO = 0.5;
  const CURVE_STEP = 0.05;

  function clampAdSpeed(value) {
    return Math.min(MAX_AD_SPEED, Math.max(MIN_AD_SPEED, clamp(value, DEFAULT_AD_SPEED)));
  }

  // progress vai de 0 a 1. Sem duração conhecida, usa a velocidade do meio.
  function adSpeedAt(currentTime, duration, maxSpeed) {
    const max = clampAdSpeed(maxSpeed);
    const middle = MIN_AD_SPEED + (max - MIN_AD_SPEED) * MIDDLE_RATIO;
    if (!Number.isFinite(duration) || duration <= 0 || !Number.isFinite(currentTime)) {
      return clamp(middle);
    }
    const progress = Math.min(1, Math.max(0, currentTime / duration));
    const edge = (1 + Math.cos(2 * Math.PI * progress)) / 2; // 1 nas pontas, 0 no meio
    const speed = middle + (max - middle) * edge;
    return clamp(Math.round(speed / CURVE_STEP) * CURVE_STEP);
  }

  VSC.adCurve = { DEFAULT_AD_SPEED, clampAdSpeed, adSpeedAt };
})(globalThis);
