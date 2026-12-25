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
`device_busy` when four jobs wait (`SRC/worker/apk_worker_voice_synth.py:44`).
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
