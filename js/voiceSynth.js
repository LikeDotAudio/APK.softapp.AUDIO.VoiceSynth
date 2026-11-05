// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* voiceSynth.js — the page's logic, with no DOM: the jobs it sends to
   Worker-VOICE_SYNTH and what it makes of the answers.

     page ── APK.audio/System/Protocols/voice_synth/outgoing/job ──▶ worker
     page ◀─ APK.audio/System/Protocols/voice_synth/incoming/result ── worker
     page ◀─ APK.audio/System/Protocols/voice_synth/incoming/api (retained: the limits)

   Every topic is built with APKContracts.Topics (never spelled here). One job
   in, one result out, matched by job_id; neither leaf is retained. The WAV is
   never on the bus: the answer carries /api/files/voice_synth/<job_id>.wav,
   which the page plays and downloads through its own origin.

   Pure enough for node: the tests hand in a stub Topics, a stub bus and fake
   timers. */

export const TOKEN = 'voice_synth';

// How long the page waits for an answer: a floor, plus time for long texts
// (Piper speaks roughly 20 characters of text per second of CPU on the bench).
export const ANSWER_FLOOR_MS = 20000;
export const ANSWER_PER_CHAR_MS = 15;

// What the page sends when the worker's own limits (incoming/api) are not in yet.
export const FALLBACK_LIMITS = Object.freeze({
  max_text_chars: 20000,
  length_scale: 1.0,
  length_scale_min: 0.25,
  length_scale_max: 4.0,
  sentence_silence: 0.35,
  sentence_silence_max: 5.0,
});

/** The three topics, from the contracts' builder. */
export function topics(T) {
  const t = (path) => T.protocols.topic({ proto: TOKEN, path });
  return { job: t(['outgoing', 'job']), result: t(['incoming', 'result']), api: t(['incoming', 'api']) };
}

/** A job id that is also a safe file name on the store: letters, digits, - only. */
export function newJobId(now = Date.now(), rand = Math.random) {
  return 'vs-' + now.toString(36) + '-' + Math.floor(rand() * 0x100000000).toString(36);
}

/** The worker's limits, read off its retained incoming/api (config.value.voice_synth). */
export function limitsFromApi(doc) {
  const section = doc && doc.config && doc.config.value && doc.config.value[TOKEN];
  const out = { ...FALLBACK_LIMITS };
  if (!section) return out;
  for (const key of Object.keys(FALLBACK_LIMITS)) {
    const n = Number(section[key]);
    if (section[key] !== undefined && Number.isFinite(n)) out[key] = n;
  }
  return out;
}

function clamp(n, lo, hi) { return Math.min(hi, Math.max(lo, n)); }

/**
 * The speak job for what is on the form, or { problem } when it cannot be sent.
 *   form = { text, voice, reader, lengthScale, sentenceSilence }
 */
export function speakJob(form, limits = FALLBACK_LIMITS, jobId = newJobId()) {
  const text = String((form && form.text) || '');
  if (!text.trim()) return { problem: 'bad_input', detail: 'There is no text to speak.' };
  if (text.length > limits.max_text_chars) {
    return { problem: 'voice_synth_text_too_long', detail: `${text.length} characters; the worker takes at most ${limits.max_text_chars} in one job.` };
  }
  const job = { job_id: jobId, op: 'speak', text };
  if (form.voice) job.voice = String(form.voice);
  const ls = Number(form.lengthScale);
  if (Number.isFinite(ls)) job.length_scale = clamp(ls, limits.length_scale_min, limits.length_scale_max);
  const ss = Number(form.sentenceSilence);
  if (Number.isFinite(ss)) job.sentence_silence = clamp(ss, 0, limits.sentence_silence_max);
  if (form.reader) job.reader = String(form.reader);
  return { job };
}

export function voicesJob(jobId = newJobId()) {
  return { job_id: jobId, op: 'voices' };
}

/** A voice as the picker shows it: "en_GB · cori · high · 22050 Hz". */
export function voiceLabel(v) {
  return [v.language, v.speaker, v.quality, v.sample_rate ? `${v.sample_rate} Hz` : ''].filter(Boolean).join(' · ');
}

/**
 * What the page does with one result document.
 *   { ok: true, result }                      — show it
 *   { ok: false, problem, detail }            — showProblem(problem, { detail })
 */
export function readResult(doc) {
  if (!doc || typeof doc !== 'object') return { ok: false, problem: 'bad_json', detail: 'The worker answered something that is not a JSON object.' };
  if (doc.ok === true && doc.result && typeof doc.result === 'object') return { ok: true, result: doc.result, elapsedMs: doc.elapsed_ms };
  return { ok: false, problem: doc.problem || 'voice_synth_failed', detail: String(doc.error || 'The worker answered ok: false with no error.') };
}

/** A spoken result checked against the contract: the url is the store's, under this job's id. */
export function checkSpoken(result, jobId) {
  const want = `${jobId}.wav`;
  if (!result || result.filename !== want || typeof result.url !== 'string' || !result.url.endsWith('/' + want)) {
    return { problem: 'bad_input', detail: `The answer does not name ${want} on the file store.` };
  }
  if (!result.url.startsWith('/api/files/')) return { problem: 'bad_input', detail: `The answer's url ${result.url} is not on the file store.` };
  return null;
}

export function answerTimeoutMs(job) {
  return ANSWER_FLOOR_MS + ANSWER_PER_CHAR_MS * String((job && job.text) || '').length;
}

/**
 * Jobs over the bus, one promise per job, kept by job_id.
 *   bus     { subscribe(topic, cb(topic, text)), publish(topic, payload, opts) }  (APKBus link)
 *   T       APKContracts.Topics
 */
export class JobClient {
  constructor(bus, T, { setTimer = setTimeout, clearTimer = clearTimeout, onApi } = {}) {
    this.bus = bus;
    this.topics = topics(T);
    this.pending = new Map();
    this.setTimer = setTimer;
    this.clearTimer = clearTimer;
    bus.subscribe(this.topics.result, (_topic, text) => this.take(text));
    if (onApi) bus.subscribe(this.topics.api, (_topic, text) => { const d = parseJson(text); if (d) onApi(d); });
  }

  /** Resolves with the result document for job.job_id; rejects { problem: 'voice_synth_no_answer' } on time-out. */
  send(job, timeoutMs = answerTimeoutMs(job)) {
    return new Promise((resolve, reject) => {
      const timer = this.setTimer(() => {
        this.pending.delete(job.job_id);
        reject({ problem: 'voice_synth_no_answer', detail: `No answer to job ${job.job_id} in ${Math.round(timeoutMs / 1000)} s.` });
      }, timeoutMs);
      this.pending.set(job.job_id, { resolve, timer });
      this.bus.publish(this.topics.job, job, { qos: 1, retain: false });
    });
  }

  take(text) {
    const doc = parseJson(text);
    if (!doc || typeof doc.job_id !== 'string') return false;
    const p = this.pending.get(doc.job_id);
    if (!p) return false;                 // someone else's job: every result shares the topic
    this.pending.delete(doc.job_id);
    this.clearTimer(p.timer);
    p.resolve(doc);
    return true;
  }
}

function parseJson(text) {
  if (text && typeof text === 'object') return text;
  try { return JSON.parse(String(text)); } catch (e) { return null; }
}
