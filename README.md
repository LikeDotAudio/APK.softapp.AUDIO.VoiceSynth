# AUDIO.VoiceSynth

> 🎙️ **Voice Synth** — Piper text-to-speech as a worker on the bus (`Worker-VOICE_SYNTH`, token `voice_synth`), and the page that drives it: type or paste text, pick a voice, set the pace, Speak, hear it, download the WAV.

📚 **Wiki:** [Documentation/README.md](Documentation/README.md) — [principles](Documentation/%F0%9F%8F%9BPhilosophy/PRINCIPLES.md), [architecture](Documentation/%F0%9F%A7%A9Manual%20and%20Artifacts/ARCHITECTURE.md), [delivery](Documentation/%F0%9F%8C%8DPublishing/DELIVERY.md).

## Manual and references
* [User manual](Documentation/%F0%9F%A7%A9Manual%20and%20Artifacts/MANUAL.md)
* [Contracts](Documentation/%F0%9F%A4%9DStandards%20and%20Protocols/CONTRACTS.md)
* [Character of the code](Documentation/%F0%9F%8F%9BPhilosophy/CHARACTER.md)
* [Development ideas](Documentation/%F0%9F%92%A1Notes%20and%20Ideas/DEVELOPMENT-IDEAS.md)

<!-- wiki:smoke -->
**Smoke test** — ✅ PASS 3/3 since 2026-11-12 00:15 EST — [results](Documentation/%F0%9F%A7%A9Manual%20and%20Artifacts/SMOKE.md)
<!-- /wiki:smoke -->

---

## 🧩 Architectural Role
* **Family**: Softapps · `AUDIO`; `display.json` group **Pipeline**, subGroup **01 · Event** (beside AUDIO.reader).
* **Worker**: one of POD.workers' stacks — `name: workers`, the two networks, `read_only`, `cap_drop: [ALL]`, no port, the runner's healthcheck. The pod's compose file `include:`s `Docker/docker-compose.yml`.
* **Engine**: [Piper](https://github.com/OHF-voice/piper1-gpl) (`piper-tts` 1.8.0, the bench's version), in process through its Python API — the same engine `WBSps.ca/youtube-editor/video.py` runs from the command line.
* **Audio moves by URL**: the WAV is PUT to the Storage-Portal file store (`/api/files/voice_synth/<job_id>.wav`) and the answer carries its url, as PROCESSOR.SampleConversion does. Nothing but the job and the answer crosses the bus.

---

## ⚙️ Repository Overview

| Path | What |
|---|---|
| `index.html`, `css/`, `js/app.js` | The page: text, voice, «quotes» voice, length scale, sentence silence, Speak, player, Download. |
| `js/voiceSynth.js` | The page's logic with no DOM: the jobs it sends, the answers it takes (`JobClient`, matched by `job_id`). |
| `vendor/apk-contracts/`, `vendor/apk-softapp/` | The SDK, copied by `.apk.scripts/vendor_contract_web.py` / `vendor_shared_web.py` — never by hand. `apk-bus.js` is linked from `/FrontEnd/shared/`. |
| `SRC/worker/apk_worker_voice_synth.py` | The worker on the Python runner: the job lane, the self-test. |
| `SRC/worker/voice_job.py` | The tool, with no bus: `handle_job`, `Engine` (Piper), `Store` (the PUT). |
| `SRC/worker/voices.py` | The voice folder: what is in it, and fetching what `config.ini` asks for. |
| `SRC/worker/config.ini`, `agent.toml` | `[voice_synth]`: voices, defaults, limits, the file store. The agent's manifest. |
| `SRC/tests/` | The job handler with a fake Piper and a fake PUT (`python3 -m unittest discover -s SRC/tests`). |
| `test/` | The page logic against the vendored contracts (`npm test`). |
| `Docker/` | The worker image and its compose stack. |

### The job

Publish to `APK.audio/System/Protocols/voice_synth/outgoing/job`, read `…/voice_synth/incoming/result` (neither retained):

```jsonc
{"job_id": "j1", "op": "voices"}
// → result {"voices": [{"id","language","quality","speaker","sample_rate","num_speakers","speakers"}],
//           "default": "en_GB-cori-high", "reader": "en_US-ryan-high", "fetch": {"<id>": "present|fetched|fetching|failed: …"}}

{"job_id": "j2", "op": "speak", "text": "Hello.", "voice": "en_GB-cori-high",
 "length_scale": 1.0, "sentence_silence": 0.35, "speaker": null, "reader": null}
// → result {"filename": "j2.wav", "url": "/api/files/voice_synth/j2.wav", "format": "wav",
//           "sample_rate": 22050, "seconds": 1.23, "voice": "en_GB-cori-high"}
```

Every answer is `{job_id, tool: "AUDIO.VoiceSynth", ok, result, error, elapsed_ms, schema: 1}`; a failure also carries `problem`, a code in `contracts/problems/problems.json`. `op` defaults to `speak`. The `job_id` names the WAV, so it is letters, digits and `. _ -` (not starting with a dot), at most 128. Details: [ARCHITECTURE](Documentation/%F0%9F%A7%A9Manual%20and%20Artifacts/ARCHITECTURE.md).

---

## 🚀 Usage
* **Run the worker**: `docker compose -f PODS/POD.workers/Docker/docker-compose.yml up -d --build` (the pod), or this stack alone: `docker compose -f PODS/POD.THIN/Softapps/AUDIO/AUDIO.VoiceSynth/Docker/docker-compose.yml up -d --build`.
* **Voices**: fetched at first start from Hugging Face (`rhasspy/piper-voices`) into the volume `apkaudio_voice-models`, by the ids in `config.ini` `voices =` (default `en_GB-cori-high, en_US-ryan-high`). To use a folder that already has them: `APK_VOICE_MODELS=/path/to/voices docker compose … up -d`.
* **The page**: open **Voice Synth** from the OS (`/APK:Softapps/AUDIO/AUDIO.VoiceSynth/index.html` on :8080).
* **Tests**: `npm test` (page) and `python3 -m unittest discover -s SRC/tests` (worker).
