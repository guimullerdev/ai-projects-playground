// node --test tests/*.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
['speed', 'ad-curve', 'rate-policy', 'site-rules', 'history'].forEach((name) => require(`../core/${name}.js`));
const { speed, adCurve, ratePolicy, siteRules, history } = globalThis.VSC;

test('clamp limita e nunca devolve número inválido', () => {
  assert.equal(speed.clamp(99), 16);
  assert.equal(speed.clamp(0), 0.1);
  assert.equal(speed.clamp(1.1 + 0.1), 1.2);
  assert.equal(speed.clamp('2.5'), 2.5);
  for (const bad of [NaN, undefined, null, 'abc', '', Infinity, {}]) assert.equal(speed.clamp(bad), 1);
});

test('format', () => {
  assert.equal(speed.format(10), '10x');
  assert.equal(speed.format(1.5), '1.5x');
  assert.equal(speed.format(1.25), '1.25x');
});

test('anúncio: rápido, médio, rápido, sem saltos', () => {
  assert.equal(adCurve.adSpeedAt(0, 30, 3), 3);
  assert.equal(adCurve.adSpeedAt(15, 30, 3), 2);
  assert.equal(adCurve.adSpeedAt(30, 30, 3), 3);
  let previous = 3;
  for (let t = 0; t <= 30; t += 0.5) {
    const value = adCurve.adSpeedAt(t, 30, 3);
    assert.ok(value >= 2 && value <= 3);
    assert.ok(Math.abs(value - previous) <= 0.11, `salto em ${t}`);
    previous = value;
  }
});

test('anúncio: entradas inválidas continuam válidas', () => {
  for (const [time, duration, max] of [[NaN, 10, 3], [1, NaN, 3], [1, 0, 3], [1, Infinity, 3], [5, 10, NaN], [99, 10, 16]]) {
    const value = adCurve.adSpeedAt(time, duration, max);
    assert.ok(value >= 1 && value <= 3);
  }
});

test('política: reset do site é desfeito, escolha da pessoa é adotada', () => {
  const base = { actual: 1, expected: 2, now: 100000 };
  assert.equal(ratePolicy.decide({ ...base, actual: 2 }), 'ignore');
  assert.equal(ratePolicy.decide(base), 'reapply');
  assert.equal(ratePolicy.decide({ ...base, lastLoadAt: 90000 }), 'reapply');
  assert.equal(ratePolicy.decide({ ...base, lastGestureAt: 99500 }), 'adopt');
  assert.equal(ratePolicy.decide({ ...base, lastGestureAt: 99500, lastLoadAt: 99600 }), 'reapply');
  assert.equal(ratePolicy.decide({ ...base, lastGestureAt: 99500, adActive: true }), 'reapply');
  assert.equal(ratePolicy.decide({ ...base, holding: true }), 'ignore');
});

test('política: para de disputar e volta depois', () => {
  const guard = ratePolicy.createFightGuard();
  for (let i = 0; i < ratePolicy.FIGHT_LIMIT; i++) assert.ok(guard.allow(i));
  assert.equal(guard.allow(10), false);
  assert.equal(guard.allow(2000), true);
});

test('regras de site', () => {
  assert.ok(siteRules.isDisabled('mail.google.com', []));
  assert.equal(siteRules.isDisabled('www.youtube.com', undefined), false);
  assert.ok(siteRules.isDisabled('m.youtube.com', ['youtube.com']));
  assert.equal(siteRules.isDisabled('notyoutube.com', ['youtube.com']), false);
  assert.equal(siteRules.isYouTube('youtube.com.evil.com'), false);
  assert.deepEqual(siteRules.toggle('www.a.com', ['b.com'], true), ['b.com', 'a.com']);
  assert.deepEqual(siteRules.toggle('a.com', ['b.com', 'a.com'], false), ['b.com']);
  assert.equal(siteRules.hostOf('chrome://extensions'), null);
});

test('histórico aprende o canal e resolve a prioridade', () => {
  const video = { videoId: 'v1', title: 'Aula', channelId: '@curso', channel: 'Curso' };
  const data = history.recordVideo(history.learnChannel(undefined, video, 1.75, 1), video, 1.75, 1);
  assert.deepEqual(history.resolveSpeed({ data, channelId: '@curso', tabSpeed: 2 }), { speed: 1.75, source: 'channel' });
  assert.deepEqual(history.resolveSpeed({ data, channelId: '@outro', tabSpeed: 2 }), { speed: 2, source: 'tab' });
  assert.equal(history.resolveSpeed({ data, channelId: '@curso', tabSpeed: 2, rememberChannels: false }).speed, 2);
  assert.equal(history.resolveSpeed({ data, channelId: '@outro' }).speed, 1);
  assert.equal(history.recordVideo(data, video, 2, 2).recent.length, 1);
});

test('histórico tem tamanho limitado e tolera dados corrompidos', () => {
  let data = { channels: null, recent: 'x' };
  for (let i = 0; i < 400; i++) {
    const video = { videoId: `v${i}`, channelId: `@c${i}` };
    data = history.recordVideo(history.learnChannel(data, video, 2, i), video, 2, i);
  }
  assert.equal(Object.keys(data.channels).length, history.MAX_CHANNELS);
  assert.equal(data.recent.length, history.MAX_RECENT);
  assert.equal(history.channelSpeed(data, '@c0'), null);
  assert.equal(history.channelSpeed({ channels: { x: { speed: 'lixo' } } }, 'x'), null);
});
