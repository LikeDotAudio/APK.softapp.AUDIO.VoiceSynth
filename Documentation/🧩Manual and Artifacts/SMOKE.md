# Smoke test — AUDIO.VoiceSynth

Is `AUDIO.VoiceSynth` deployed? Written by `.apk.scripts/smoke.py` from the module's own shape; what each check means is in that script's header.

← [Wiki home](../README.md)

**✅ PASS** — 3/3 checks, since 2026-11-12 00:15 EST

| Check | Target | Result | Detail |
|---|---|---|---|
| pushed | [APK.softapp.AUDIO.VoiceSynth](https://github.com/LikeDotAudio/APK.softapp.AUDIO.VoiceSynth.git) | ✅ | HEAD is on origin |
| container | `Worker-VOICE_SYNTH` | ✅ | running, healthy |
| web | [index.html](https://apk.audio/APK%3ASoftapps/AUDIO/AUDIO.VoiceSynth/index.html) | ✅ | HTTP 200 |

Re-run: `python3 .apk.scripts/smoke.py PODS/POD.THIN/Softapps/AUDIO/AUDIO.VoiceSynth`

<!-- smoke:sig 39e387d0a8ee since 2026-11-12 00:15 EST -->
