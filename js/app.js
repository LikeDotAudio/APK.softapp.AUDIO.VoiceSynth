// Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
// MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
/* app.js — the Voice Synth page: the form, the bus, the player. The logic it
   drives is js/voiceSynth.js; errors are APKSoftapp.showProblem cards with codes
   from contracts/problems/problems.json. */

import {
  JobClient, topics, limitsFromApi, readResult, checkSpoken, speakJob, voicesJob, voiceLabel, FALLBACK_LIMITS,
} from './voiceSynth.js';

const S = window.APKSoftapp;
const $ = (id) => document.getElementById(id);

let client = null;
let limits = { ...FALLBACK_LIMITS };
let busy = false;

function state(text, tone) {
  const el = $('job-state');
  el.textContent = text;
  el.setAttribute('data-apk-state', tone);
}

function problem(code, detail, onRetry) {
  S.showProblem(code, { detail, subject: 'Voice Synth', onRetry, into: $('problem-slot') });
}

function clearProblem() { $('problem-slot').textContent = ''; }

function applyLimits(api) {
  limits = limitsFromApi(api);
  const ls = $('length-scale');
  ls.min = String(limits.length_scale_min);
  ls.max = String(limits.length_scale_max);
  $('sentence-silence').max = String(limits.sentence_silence_max);
  if (!$('length-scale').dataset.touched) { ls.value = String(limits.length_scale); showPace(); }
  if (!$('sentence-silence').dataset.touched) { $('sentence-silence').value = String(limits.sentence_silence); showPace(); }
  countChars();
}

function showPace() {
  $('length-scale-value').textContent = Number($('length-scale').value).toFixed(2);
  $('sentence-silence-value').textContent = Number($('sentence-silence').value).toFixed(2) + ' s';
}

function countChars() {
  const n = $('text').value.length;
  const el = $('char-count');
  el.textContent = `${n} / ${limits.max_text_chars}`;
  el.setAttribute('data-apk-state', n > limits.max_text_chars ? 'failed' : 'ok');
}

function fillVoices(result) {
  const pick = $('voice');
  const reader = $('reader');
  const keep = pick.value;
  pick.textContent = '';
  reader.textContent = '';
  reader.appendChild(new Option('— one voice for everything —', ''));
  for (const v of result.voices || []) {
    pick.appendChild(new Option(`${v.id} (${voiceLabel(v)})`, v.id));
    reader.appendChild(new Option(v.id, v.id));
  }
  pick.value = keep && (result.voices || []).some((v) => v.id === keep) ? keep : (result.default || '');
  const waiting = Object.entries(result.fetch || {}).filter(([, s]) => s === 'waiting' || s === 'fetching');
  const failed = Object.entries(result.fetch || {}).filter(([, s]) => String(s).startsWith('failed'));
  $('voice-note').textContent = waiting.length
    ? `Still fetching: ${waiting.map(([id]) => id).join(', ')} — ask again in a minute.`
    : `${(result.voices || []).length} voice(s) on the worker.`;
  if (failed.length) problem('voice_synth_voice_missing', failed.map(([id, s]) => `${id}: ${s}`).join('; '), loadVoices);
  if (!(result.voices || []).length && !waiting.length) problem('voice_synth_voice_missing', 'The worker has no voice.', loadVoices);
}

async function loadVoices() {
  if (!client) return;
  $('voice-note').textContent = 'Asking the worker for its voices…';
  try {
    const answer = readResult(await client.send(voicesJob(), 10000));
    if (!answer.ok) return problem(answer.problem, answer.detail, loadVoices);
    fillVoices(answer.result);
  } catch (err) {
    $('voice-note').textContent = 'No voices: the worker did not answer.';
    problem(err.problem || 'voice_synth_no_answer', err.detail, loadVoices);
  }
}

async function speak() {
  if (busy) return;
  clearProblem();
  const built = speakJob({
    text: $('text').value,
    voice: $('voice').value,
    reader: $('reader').value,
    lengthScale: $('length-scale').value,
    sentenceSilence: $('sentence-silence').value,
  }, limits);
  if (built.problem) return problem(built.problem, built.detail);
  if (!client) return problem(S.contracts() ? 'bus_missing' : 'sdk_missing', 'Speaking needs the bus and Worker-VOICE_SYNTH.');
  const job = built.job;
  busy = true;
  $('btn-speak').disabled = true;
  $('download').hidden = true;
  state(`Speaking — job ${job.job_id} sent, waiting for the worker…`, 'pending');
  try {
    const answer = readResult(await client.send(job));
    if (!answer.ok) {
      state(`Job ${job.job_id} failed.`, 'failed');
      return problem(answer.problem, answer.detail, speak);
    }
    const wrong = checkSpoken(answer.result, job.job_id);
    if (wrong) { state(`Job ${job.job_id}: unexpected answer.`, 'failed'); return problem(wrong.problem, wrong.detail); }
    const r = answer.result;
    state(`Done: ${r.seconds} s of ${r.voice}${r.reader ? ' + ' + r.reader : ''} at ${r.sample_rate} Hz, in ${answer.elapsedMs} ms.`, 'ok');
    const player = $('player');
    player.src = r.url;
    player.hidden = false;
    player.play().catch((err) => problem(err && err.name === 'NotAllowedError' ? 'permission_denied' : 'file_unreadable',
      `${r.url}: ${err && err.message}`));
    const dl = $('download');
    dl.href = r.url;
    dl.download = r.filename;
    dl.hidden = false;
  } catch (err) {
    state(`Job ${job.job_id}: no answer.`, 'failed');
    problem(err.problem || 'voice_synth_no_answer', err.detail, speak);
  } finally {
    busy = false;
    $('btn-speak').disabled = false;
  }
}

async function connect() {
  const C = S.contracts();
  if (!C) { state('No SDK: the contracts bundle did not load.', 'failed'); return problem('sdk_missing'); }
  const link = await S.bus();
  if (!link) {
    state('No bus: open Voice Synth from the APK.audio OS.', 'failed');
    return problem(window.APKBus ? 'broker_unreachable' : 'bus_missing', 'Speaking needs the bus and Worker-VOICE_SYNTH.', connect);
  }
  client = new JobClient(link, C.Topics, { onApi: applyLimits });
  state('Ready.', 'ok');
  loadVoices();
}

document.addEventListener('DOMContentLoaded', () => {
  const C = S.contracts();
  const tp = C ? topics(C.Topics) : {};
  S.describe({
    name: 'Voice Synth',
    does: 'Speaks typed or pasted text with Piper on Worker-VOICE_SYNTH, in one of its voices, and plays and downloads the WAV it stores on the file store.',
    inputs: [
      { name: 'Text', from: 'typed or pasted into the box (at most the worker\'s max_text_chars)', kind: 'screen' },
      { name: 'Voices', from: 'the worker\'s voices job: every Piper model in its voice folder', kind: 'bus', topic: tp.result },
      { name: 'Limits', from: 'the worker\'s retained self-description (config.ini [voice_synth])', kind: 'bus', topic: tp.api },
    ],
    outputs: [
      { name: 'Speak job', to: 'Worker-VOICE_SYNTH: text, voice, reader, length scale, sentence silence', kind: 'bus', topic: tp.job },
      { name: 'The WAV', to: 'played here and downloadable, from /api/files/voice_synth/<job_id>.wav on the file store', kind: 'file' },
    ],
    controls: [
      { name: 'Voice', how: 'the voice the narration is spoken in' },
      { name: '«Quotes» in', how: 'a second voice for text inside « » (a quoted document), or one voice for all' },
      { name: 'Length scale', how: 'how drawn out the words are: below 1 is faster, above is slower' },
      { name: 'Sentence silence', how: 'the pause between sentences, in seconds' },
      { name: '🗣️ Speak (Ctrl+Enter)', how: 'send the job; the WAV plays when the worker answers' },
      { name: '⬇ Download', how: 'save the last WAV' },
      { name: '↻ Voices', how: 'ask the worker for its voices again' },
    ],
    problems: ['voice_synth_no_answer', 'voice_synth_voice_missing', 'voice_synth_text_too_long', 'voice_synth_failed',
      'voice_synth_store_refused', 'bad_input', 'bus_missing', 'sdk_missing', 'file_unreadable'],
  });
  for (const id of ['length-scale', 'sentence-silence']) {
    $(id).addEventListener('input', (e) => { e.target.dataset.touched = '1'; showPace(); });
  }
  $('text').addEventListener('input', countChars);
  $('text').addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) speak(); });
  $('btn-speak').addEventListener('click', speak);
  $('btn-voices').addEventListener('click', loadVoices);
  showPace();
  countChars();
  connect();
});
