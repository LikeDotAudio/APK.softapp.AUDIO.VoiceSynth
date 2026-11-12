# Delivery — AUDIO.VoiceSynth

How it is built, tested and shipped, and where it lands.

← [Wiki home](../README.md)

| Step | What happens | Automated? |
|---|---|---|
| Page | No build: plain HTML, a module script and the vendored SDK (`vendor/`, refreshed only by `.apk.scripts/vendor_contract_web.py` and `vendor_shared_web.py`). The Softapps tree is copied into **WEB.Frontend-Assets**; the page lands at `/APK:Softapps/AUDIO/AUDIO.VoiceSynth/index.html` (the root `.dockerignore` drops `SRC/**/*.py`, nginx 404s `.ini`). | Copy automatic on `up-stack.sh WEB.Frontend-Assets`. |
| Worker image | `Docker/Dockerfile` → `worker-voice-synth:local`. Context is this repository (`.dockerignore` trims it to `SRC/worker`); the Python runner and `contracts/python` are cloned from APK.plugin.SDK `sdk-v2.0` (commit `8eb3857` checked); `piper-tts==1.8.0`, `onnxruntime==1.31.0`, `paho-mqtt==2.1.0` from PyPI on `python:3.12-slim-bookworm`. No voice in the image. | By hand. |
| Voices | Fetched at first start into the volume `apkaudio_voice-models` (or `APK_VOICE_MODELS=<folder>` bound at `/voices`). | At start. |
| Run | `docker compose -f PODS/POD.workers/Docker/docker-compose.yml up -d --build`, container `Worker-VOICE_SYNTH` in project `workers`. | By hand. |
| Check | `npm test`; `python3 -m unittest discover -s SRC/tests`; the self-test (`outgoing/selftest` = `engaged`, then `outgoing/selftest_run` = `self`). | By hand. |
| Publish | `git push` to <https://github.com/LikeDotAudio/APK.softapp.AUDIO.VoiceSynth>; `.apk.scripts/deploy_all.py` pushes every submodule. | By hand. |
| Smoke | `.apk.scripts/smoke.py` checks HEAD is on origin ([SMOKE](../%F0%9F%A7%A9Manual%20and%20Artifacts/SMOKE.md)). | By hand. |

## Delivered 2026-11-11 – 2026-11-12

From this repository's own commits (the commit message is the record):

- vendor: apk-contracts web bundle refreshed from contracts/generated/web (report.ts: LogLine + ProblemRecord, System/Problems family) (`b801313`)
- vendor/apk-softapp: re-vendored — every problem card is reported through the SDK (ROAD-3695 step 2) (`a4248a8`)
- vendor: apk-contracts web bundle refreshed from contracts/generated/web (five report codes, ROAD-3695; unit-gate, ROAD-3684) (`ade2207`)
- re-vendor apk-contracts web bundle: contracts 2.4.0 retires APK.audio/Tests/{suite} (ROAD-3729) (`fc4868b`)
- pin sdk-v2.4 (ROAD-3731: contracts 2.4.0 published) (`da48ef3`)
- wiki: lanes, README and smoke result refreshed (wiki.py + smoke.py) (`8ae2d5d`)
- Dockerfile: SDK_COMMIT is sdk-v2.4's own (24496d9) — it pinned v2.3's 46bba0a under the v2.4 tag, so the sdk stage's clone check failed every rebuild (`7ed7efd`)
- vendor: apk-contracts re-vendored (contracts gained the youtube_audio problem codes, root f013ba68a) (`fde8bcc`)
- vendor/apk-contracts: refresh to contracts/generated/web after ROAD-3759 (contracts split; CHAT_TOPIC origin note) (`6a89b44`)
- vendor: apk-softapp / apk-table re-joined from their parts (one GENERATED banner line; ROAD-3762) (`680a6c9`)
- Dockerfile: take the runner as the SDK tag holds it — module or package — staged in /out/runner (ROAD-3775) (`eef15b1`)

## Releases
- **Released `2.0.0`, tag `v2.0.0`** (2026-11-05, ROAD-3452, the owner's V2) — on `sdk-v2.0` (contracts 2.0.0); every manifest says 2.0.0; GitHub release `v2.0.0`.
