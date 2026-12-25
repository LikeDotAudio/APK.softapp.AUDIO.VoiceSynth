# Architecture — AUDIO.VoiceSynth

How to use it and how it works inside.

← [Wiki home](../README.md)

## Parts

| Part | Where | What it does |
|---|---|---|
| Page | `index.html`, `js/app.js`, `css/voiceSynth.css` | The form and the player; `APKSoftapp.describe`, `showProblem`. |
| Page logic | `js/voiceSynth.js` | `speakJob`, `voicesJob`, `readResult`, `checkSpoken`, `JobClient` (one promise per `job_id`, a time-out = `voice_synth_no_answer`). |
| Worker | `SRC/worker/apk_worker_voice_synth.py` | The Python runner's job lane (queue of 4, then `busy`), the voice fetch thread, the self-test. |
| Tool | `SRC/worker/voice_job.py` | `handle_job`: the envelope, `Worker.speak` / `list_voices`, `Engine` (Piper, two models kept loaded), `Store` (PUT). |
| Voices | `SRC/worker/voices.py` | `catalogue` (every whole `.onnx` + `.onnx.json`), `Fetcher` (config's `voices` from `voice_url_format`). |
| Stack | `Docker/` | `worker-voice-synth:local`, container `Worker-VOICE_SYNTH`, project `workers`, volume `apkaudio_voice-models` at `/voices`. |

## How a speak job flows

```text
page / video worker            broker                     Worker-VOICE_SYNTH                Storage-Portal
  │ sub …/voice_synth/incoming/result
  │ pub …/voice_synth/outgoing/job ──▶ │ ──▶ job lane
  │   {"job_id":"j2","text":"Hello."}  │       │ Piper: one chunk per sentence,
  │                                    │       │ sentence_silence between
  │                                    │       │ PUT /api/files/voice_synth/j2.wav ──▶ 201 (409 if it exists)
  │ ◀── …/incoming/result ◀────────────│ ◀─────┘
  │   {"job_id":"j2","ok":true,"result":{"url":"/api/files/voice_synth/j2.wav",…}}
  │ GET /api/files/voice_synth/j2.wav (page: through :8080; a worker: http://Storage-Portal) ─────────▶
```

## The job contract

Envelope in: `job_id` (required), `op` (`speak` by default, or `voices`).

| op | Job fields | `result` |
|---|---|---|
| `voices` | — | `{voices: [{id, language, quality, speaker, sample_rate, num_speakers, speakers}], default, reader, fetch: {id: state}}` |
| `speak` | `text` (required); `voice` (default `default_voice`); `length_scale` (`length_scale_min..max`, default `length_scale`); `sentence_silence` (0..`sentence_silence_max` s); `speaker` (number or name, multi-speaker voices only); `reader` (`true` = `reader_voice`, or a voice id: text inside `« »` is read in it, as `video.py` does) | `{filename: "<job_id>.wav", url: "/api/files/voice_synth/<job_id>.wav", format: "wav", sample_rate, seconds, voice}` (+ `reader` when used) |

Envelope out: `{job_id, tool: "AUDIO.VoiceSynth", ok, result, error, elapsed_ms, schema: 1}`, and on failure `problem`:

| `problem` | When |
|---|---|
| `bad_input` | not JSON, no `job_id`, unknown `op`, no text, a `job_id` that is not a safe file name, a malformed voice id, a pace out of range, a bad speaker |
| `voice_synth_text_too_long` | over `max_text_chars`, the job over `max_job_bytes`, or the WAV over `max_wav_bytes` |
| `voice_synth_voice_missing` | the voice is not in the folder (still fetching, failed, or never configured) |
| `voice_synth_failed` | Piper raised or produced no audio |
| `voice_synth_store_refused` | the PUT failed: 404 (no `voice_synth` prefix), 409 (reused `job_id`), 401/403, 413, unreachable |
| `device_busy` | four jobs already wait |

The page adds `voice_synth_no_answer` when no result comes back in time.

## config.ini `[voice_synth]`

| Key | Default | What |
|---|---|---|
| `voices` | `en_GB-cori-high, en_US-ryan-high` | Piper ids fetched at start when missing |
| `default_voice` / `reader_voice` | `en_GB-cori-high` / `en_US-ryan-high` | the narrator and the «quoted documents» voice |
| `voice_dir` | `/voices` | the model folder (`APK_VOICE_DIR` overrides) |
| `voice_url_format` | Hugging Face `rhasspy/piper-voices` | `{family}/{language}/{name}/{quality}/{id}{ext}` |
| `fetch_on_start`, `fetch_timeout_s` | `true`, 900 | |
| `max_loaded_voices` | 2 | models kept in memory |
| `max_job_bytes`, `max_text_chars` | 262144, 20000 | |
| `length_scale`, `sentence_silence` | 1.0, 0.35 | the pace when a job does not say |
| `length_scale_min`, `length_scale_max`, `sentence_silence_max` | 0.25, 4.0, 5.0 | what a job may ask for |
| `file_store_origin`, `file_store_path` | `http://Storage-Portal`, `/api/files/voice_synth/` | where the WAV goes |
| `max_wav_bytes`, `put_timeout_s` | 134217728, 60 | |

## Sending a job by hand

```bash
T=APK.audio/System/Protocols/voice_synth
mosquitto_sub -h 127.0.0.1 -t "$T/incoming/result" -C 1 &
mosquitto_pub -h 127.0.0.1 -t "$T/outgoing/job" -m '{"job_id":"t1","op":"voices"}'
mosquitto_sub -h 127.0.0.1 -t "$T/incoming/result" -C 1 &
mosquitto_pub -h 127.0.0.1 -t "$T/outgoing/job" -m '{"job_id":"t2","text":"Hello from the bench."}'
curl -sO http://127.0.0.1:8080/api/files/voice_synth/t2.wav
```

## Build note
The image takes the plugin runner from `APK.plugin.SDK`. The Dockerfile sets `SDK_TAG=sdk-v2.5` and `SDK_COMMIT` to the commit of `sdk-v2.4` (`Docker/Dockerfile:26`). The check after the clone fails, so the build stops.

The file store allow-list now has the `voice_synth` prefix (root `DATABASE.server.SQL/SRC/nginx.conf`).
