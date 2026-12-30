// Decide o que fazer quando a velocidade do vídeo muda sem ter sido a extensão.
(function (root) {
  const VSC = (root.VSC = root.VSC || {});
  const { same } = VSC.speed;

  const GESTURE_WINDOW_MS = 1000;
  const LOAD_WINDOW_MS = 1500;
  const FIGHT_WINDOW_MS = 1000;
  const FIGHT_LIMIT = 8;

  // 'ignore'  já está certo, ou é temporário (segurar para 2x no YouTube)
  // 'adopt'   a pessoa usou o controle de velocidade do próprio player
  // 'reapply' o site mudou sozinho: volta para a velocidade escolhida
  function decide({ actual, expected, now, lastGestureAt = -Infinity, lastLoadAt = -Infinity, adActive = false, holding = false }) {
    if (same(actual, expected)) return 'ignore';
    if (adActive) return 'reapply';
    if (holding) return 'ignore';
    if (now - lastLoadAt < LOAD_WINDOW_MS) return 'reapply';
    return now - lastGestureAt < GESTURE_WINDOW_MS ? 'adopt' : 'reapply';
  }

  // Evita disputa infinita com um site que força a velocidade o tempo todo:
  // passado o limite, só a verificação periódica volta a tentar.
  function createFightGuard() {
    let attempts = [];
    return {
      allow(now) {
        attempts = attempts.filter((at) => now - at < FIGHT_WINDOW_MS);
        if (attempts.length >= FIGHT_LIMIT) return false;
        attempts.push(now);
        return true;
      },
    };
  }

  VSC.ratePolicy = { GESTURE_WINDOW_MS, LOAD_WINDOW_MS, FIGHT_LIMIT, decide, createFightGuard };
})(globalThis);
