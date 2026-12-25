# Contracts — AUDIO.VoiceSynth

## Bus topics
Base: `APK.audio/System/Protocols/voice_synth/`.

| Topic | Direction for the worker | Retained | Payload | Kept by |
|---|---|---|---|---|
| `outgoing/job` | subscribe, QoS 1 | no | job | `SRC/worker/apk_worker_voice_synth.py:166` |
| `incoming/result` | publish, QoS 1 | no | result | `SRC/worker/apk_worker_voice_synth.py:158` |
| `incoming/api` | publish (runner) | yes | self-description and config | `js/voiceSynth.js:47` |
| `config` | publish (runner) | yes | `config.ini` values | `SRC/worker/config.ini:5` |

The page builds its topics with `APKContracts.Topics.protocols.topic` (`js/voiceSynth.js:36`).

## Job
| Field | Meaning |
|---|---|
| `job_id` | required. Letters, digits, `.`, `_`, `-`, at most 128, not starting with a dot (`SRC/worker/voice_job.py:68`) |
| `op` | `speak` (default) or `voices` (`SRC/worker/voice_job.py:58`) |
| `text` | required for `speak`, at most `max_text_chars` |
| `voice` | a Piper voice id. Default is `default_voice` |
| `length_scale` | `length_scale_min` to `length_scale_max` |
| `sentence_silence` | 0 to `sentence_silence_max` seconds |
| `speaker` | number or name, for voices with many speakers |
| `reader` | `true`, or a voice id, for text in « » |

## Result
`{ schema: 1, job_id, tool: "AUDIO.VoiceSynth", ok, result, error, elapsed_ms }`. A failure adds `problem` (`SRC/worker/voice_job.py:152`).
* `voices` returns `voices`, `default`, `reader` and `fetch`.
* `speak` returns `filename`, `url`, `format`, `sample_rate`, `seconds`, `voice` and `reader` if used.

## Problem codes
`bad_input`, `voice_synth_text_too_long`, `voice_synth_voice_missing`, `voice_synth_failed`, `voice_synth_store_refused` (`SRC/worker/voice_job.py:61`).
`device_busy` when four jobs wait (`SRC/worker/apk_worker_voice_synth.py:44`); that answer has no `schema` (`:113`).
The page adds `voice_synth_no_answer` after 20000 ms plus 15 ms per character (`js/voiceSynth.js:22`). The `voices` call waits 10 seconds.
All codes are in the root `contracts/problems/problems.json`.

## File store
The worker sends `PUT http://Storage-Portal/api/files/voice_synth/<job_id>.wav` with `Content-Type: audio/wav` (`SRC/worker/voice_job.py:222`).
The store does not overwrite. The WAV never goes on the bus.

## Page job ids
`vs-<time in base 36>-<random in base 36>` (`js/voiceSynth.js:42`).

## Configuration: `config.ini` `[voice_synth]`
The keys and the defaults are in [the architecture page](../%F0%9F%A7%A9Manual%20and%20Artifacts/ARCHITECTURE.md#configini-voice_synth). The file is `SRC/worker/config.ini:6` and it is checked by `SRC/worker/voice_job.py:106`.

## Environment
| Variable | Meaning | Kept by |
|---|---|---|
| `APK_VOICE_DIR` | overrides `voice_dir` | `SRC/worker/voice_job.py:126` |
| `APK_PLUGIN_RUNNER_PATH` | where the runner is | `SRC/worker/apk_worker_voice_synth.py:48` |
| `APK_VOICE_MODELS` | host folder bound to `/voices` | `Docker/docker-compose.yml:53` |
| `APK_POD`, `MQTT_HOST`, `MQTT_PORT`, `APK_MQTT_USERNAME`, `APK_MQTT_PASSWORD`, `APK_NODE`, `APK_IMAGE_REV` | broker and identity | `Docker/docker-compose.yml:56` |

## Container
Image `worker-voice-synth:local`, container `Worker-VOICE_SYNTH`, project `workers`, volume `apkaudio_voice-models`, network `apk-audio_default` (`Docker/docker-compose.yml:37`). It publishes no port. The root is read only and all capabilities are dropped.

## App description and manifest
The page calls `APKSoftapp.describe()` with inputs, outputs, controls and problems (`js/app.js:148`).
`display.json` asks for `requires.workers` `voice_synth` and `requires.services` `broker` (`display.json:14`).
The walker keeps only `plugins`, `services` and `api` from `requires`, so `workers` does not reach the tile (`WEB.OsApi/SRC/osapi/displays.py:106`).

## Exported functions (`js/voiceSynth.js`)
`topics`, `newJobId`, `limitsFromApi`, `speakJob`, `voicesJob`, `voiceLabel`, `readResult`, `checkSpoken`, `answerTimeoutMs`, `JobClient`, `TOKEN`, `FALLBACK_LIMITS`.

## Voices
* A voice id is `<language>-<name>-<quality>`, for example `en_GB-cori-high` (`SRC/worker/voices.py:31`). A voice is the pair `<id>.onnx` and `<id>.onnx.json` in the voice folder; a download uses `.<name>.part` and a rename (`SRC/worker/voices.py:111`).
* A `voices` entry is `{ id, language, quality, speaker, sample_rate, num_speakers, speakers }` (`SRC/worker/voices.py:77`). A `fetch` state is `waiting`, `fetching`, `present`, `fetched` or `failed: <why>`.
* Downloads use `voice_url_format` with `{family} {language} {name} {quality} {id} {ext}`; the default points at `rhasspy/piper-voices` on Hugging Face (`SRC/worker/config.ini:35`).
* A job over `max_job_bytes` is `voice_synth_text_too_long`; so is a WAV over `max_wav_bytes` (`SRC/worker/voice_job.py:422`, `:387`). Store answers other than 200, 201 and 204 are `voice_synth_store_refused` (`:246`).
* Text between « » goes to the reader voice; both voices must have one sample rate (`SRC/worker/voice_job.py:400`, `:375`).

## Page reading of the worker
The page takes its limits from `config.value.voice_synth` of `incoming/api` (`js/voiceSynth.js:47`), and accepts a result only if `filename` is `<job_id>.wav` and `url` starts with `/api/files/` (`js/voiceSynth.js:101`). Ctrl+Enter speaks (`js/app.js:176`). It loads `/FrontEnd/shared/apk-bus.js` (`index.html:61`).

## Ports, telemetry and build
The runner telemetry is on loopback port 8237 (`SRC/worker/agent.toml:21`). The health check is `apk-plugin-health` (`Docker/docker-compose.yml:67`). The image build context is this repository; `ARG SDK`, `SDK_TAG` `sdk-v2.5` and `SDK_COMMIT` pin the plugin SDK (`Docker/Dockerfile:25`). It installs `piper-tts==1.8.0`, `onnxruntime==1.31.0` and `paho-mqtt==2.1.0` and runs as user 10001. `npm test` runs the page tests; `npm run test:worker` runs `python3 -m unittest discover -s SRC/tests`.

## Audit coverage
Read: `SRC/worker/*` (the module docstring of `voices.py` and comment lines of `config.ini` in part), `Docker/Dockerfile`, `Docker/docker-compose.yml` (comment lines omitted), `.dockerignore`, `.gitignore`, `display.json`, `index.html`, `package.json`, `js/app.js`, `js/voiceSynth.js`.
Not read: `README.md`, `css/voiceSynth.css`, `SRC/tests/test_voice_job.py`, `test/voiceSynth.test.mjs`. `vendor/` is vendored code. The claim about `WEB.OsApi` above was not re-checked in that repository.
