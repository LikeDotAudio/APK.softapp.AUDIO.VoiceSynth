// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* The page's logic against the VENDORED contracts bundle (the real topic
   builders) and a stub bus: the jobs it sends, the answers it takes. */

import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import {
  JobClient, topics, newJobId, limitsFromApi, speakJob, voicesJob, readResult, checkSpoken,
  voiceLabel, answerTimeoutMs, FALLBACK_LIMITS, ANSWER_FLOOR_MS,
} from '../js/voiceSynth.js';

const here = (p) => fileURLToPath(new URL(p, import.meta.url));
const read = (p) => fs.readFileSync(here(p), 'utf8');

function contracts() {
  const sandbox = { globalThis: {} };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(read('../vendor/apk-contracts/apk-contracts.global.js'), sandbox);
  return sandbox.APKContracts || sandbox.globalThis.APKContracts;
}
const C = contracts();
const T = C.Topics;

function stubBus() {
  const subs = [];
  const sent = [];
  return {
    subs, sent,
    subscribe(topic, cb) { subs.push({ topic, cb }); },
    publish(topic, payload, opts) { sent.push({ topic, payload, opts }); },
    deliver(topic, text) { subs.filter((s) => s.topic === topic).forEach((s) => s.cb(topic, text)); },
  };
}

function fakeTimers() {
  const timers = [];
  return {
    timers,
    setTimer: (fn, ms) => { const t = { fn, ms, cleared: false }; timers.push(t); return t; },
    clearTimer: (t) => { t.cleared = true; },
    fire() { timers.filter((t) => !t.cleared).forEach((t) => t.fn()); },
  };
}

test('the topics come from the contracts builder, on the worker token', () => {
  const t = topics(T);
  assert.equal(t.job, T.protocols.topic({ proto: 'voice_synth', path: ['outgoing', 'job'] }));
  assert.ok(t.job.endsWith('/System/Protocols/voice_synth/outgoing/job'), t.job);
  assert.ok(t.result.endsWith('/voice_synth/incoming/result'), t.result);
  assert.ok(t.api.endsWith('/voice_synth/incoming/api'), t.api);
});

test('no hand-written topic in the page source', () => {
  for (const f of ['../js/voiceSynth.js', '../js/app.js', '../index.html']) {
    assert.doesNotMatch(read(f), /['"`]APK\.audio\//, f);
  }
});

test('a job id is a safe file name on the store, and unique', () => {
  const a = newJobId(1700000000000, () => 0.5);
  assert.match(a, /^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$/);
  assert.notEqual(newJobId(), newJobId());
});

test('a speak job carries the form, clamped to the worker limits', () => {
  const { job } = speakJob({ text: 'Hello.', voice: 'en_GB-cori-high', reader: 'en_US-ryan-high', lengthScale: '9', sentenceSilence: '-1' },
    FALLBACK_LIMITS, 'j1');
  assert.deepEqual(job, { job_id: 'j1', op: 'speak', text: 'Hello.', voice: 'en_GB-cori-high', reader: 'en_US-ryan-high',
    length_scale: FALLBACK_LIMITS.length_scale_max, sentence_silence: 0 });
  const plain = speakJob({ text: 'Hi', voice: '', reader: '', lengthScale: '1.1', sentenceSilence: '0.2' }, FALLBACK_LIMITS, 'j2').job;
  assert.equal('voice' in plain || 'reader' in plain, false, 'no voice: the worker default');
  assert.equal(plain.length_scale, 1.1);
});

test('a speak job refuses empty and over-long text with a catalogue code', () => {
  assert.equal(speakJob({ text: '  ' }).problem, 'bad_input');
  const limits = { ...FALLBACK_LIMITS, max_text_chars: 5 };
  assert.equal(speakJob({ text: 'too long' }, limits).problem, 'voice_synth_text_too_long');
});

test('the limits are read off the worker\'s retained incoming/api', () => {
  const api = { config: { value: { voice_synth: { max_text_chars: '500', length_scale: '1.2', voices: 'x' } } } };
  const l = limitsFromApi(api);
  assert.equal(l.max_text_chars, 500);
  assert.equal(l.length_scale, 1.2);
  assert.equal(l.sentence_silence, FALLBACK_LIMITS.sentence_silence);
  assert.deepEqual(limitsFromApi(null), FALLBACK_LIMITS);
});

test('results: ok, failure with its problem code, and the url contract', () => {
  const ok = { job_id: 'j1', tool: 'AUDIO.VoiceSynth', ok: true, error: null, elapsed_ms: 12,
    result: { filename: 'j1.wav', url: '/api/files/voice_synth/j1.wav', format: 'wav', sample_rate: 22050, seconds: 1.2, voice: 'en_GB-cori-high' } };
  assert.deepEqual(readResult(ok), { ok: true, result: ok.result, elapsedMs: 12 });
  assert.equal(checkSpoken(ok.result, 'j1'), null);
  assert.equal(checkSpoken(ok.result, 'j2').problem, 'bad_input');
  assert.equal(checkSpoken({ ...ok.result, url: 'http://evil/j1.wav' }, 'j1').problem, 'bad_input');
  const bad = { job_id: 'j1', ok: false, result: null, error: 'PUT …: HTTP 404', problem: 'voice_synth_store_refused' };
  assert.deepEqual(readResult(bad), { ok: false, problem: 'voice_synth_store_refused', detail: 'PUT …: HTTP 404' });
  assert.equal(readResult({ ok: false, error: 'x' }).problem, 'voice_synth_failed');
  assert.equal(readResult(null).problem, 'bad_json');
});

test('the job client publishes once and keeps only its own answer', async () => {
  const bus = stubBus();
  const timers = fakeTimers();
  const client = new JobClient(bus, T, timers);
  const t = topics(T);
  assert.deepEqual(bus.subs.map((s) => s.topic), [t.result]);
  const job = voicesJob('mine');
  const answer = client.send(job, 1000);
  assert.deepEqual(bus.sent, [{ topic: t.job, payload: job, opts: { qos: 1, retain: false } }]);
  bus.deliver(t.result, JSON.stringify({ job_id: 'someone-else', ok: true, result: {} }));
  bus.deliver(t.result, 'not json');
  assert.equal(client.pending.size, 1);
  bus.deliver(t.result, JSON.stringify({ job_id: 'mine', ok: true, result: { voices: [] } }));
  assert.deepEqual((await answer).result, { voices: [] });
  assert.equal(timers.timers[0].cleared, true);
  assert.equal(client.pending.size, 0);
});

test('no answer in time is the voice_synth_no_answer problem', async () => {
  const bus = stubBus();
  const timers = fakeTimers();
  const client = new JobClient(bus, T, timers);
  const p = client.send(voicesJob('lost'), 1000);
  timers.fire();
  await assert.rejects(p, (e) => e.problem === 'voice_synth_no_answer' && /lost/.test(e.detail));
});

test('incoming/api reaches onApi', () => {
  const bus = stubBus();
  const seen = [];
  new JobClient(bus, T, { ...fakeTimers(), onApi: (d) => seen.push(d) });
  bus.deliver(topics(T).api, JSON.stringify({ token: 'voice_synth' }));
  assert.deepEqual(seen, [{ token: 'voice_synth' }]);
});

test('labels and time-outs', () => {
  assert.equal(voiceLabel({ language: 'en_GB', speaker: 'cori', quality: 'high', sample_rate: 22050 }), 'en_GB · cori · high · 22050 Hz');
  assert.equal(answerTimeoutMs({ text: '' }), ANSWER_FLOOR_MS);
  assert.ok(answerTimeoutMs({ text: 'x'.repeat(20000) }) > ANSWER_FLOOR_MS + 60000);
});

const CATALOGUE = here('../../../../../../contracts/problems/problems.json');
test('every problem code the page names is in the monorepo catalogue', { skip: !fs.existsSync(CATALOGUE) && 'not inside the APK.audio checkout' }, () => {
  const catalogue = JSON.parse(fs.readFileSync(CATALOGUE, 'utf8')).problems;
  const named = new Set([...read('../js/app.js').matchAll(/'((?:voice_synth_|bad_|bus_|sdk_|file_|broker_|permission_)[a-z_]*)'/g)].map((m) => m[1]));
  for (const code of named) assert.ok(code in catalogue, `${code} is not in contracts/problems/problems.json`);
});

test('the page loads the SDK in the documented order', () => {
  const html = read('../index.html');
  const order = ['vendor/apk-contracts/apk-contracts.global.js', '/FrontEnd/shared/apk-bus.js', 'vendor/apk-softapp/apk-softapp.js', 'js/app.js'];
  const at = order.map((s) => html.indexOf(s));
  assert.ok(at.every((i) => i > 0), at.join());
  assert.deepEqual([...at].sort((a, b) => a - b), at);
});
