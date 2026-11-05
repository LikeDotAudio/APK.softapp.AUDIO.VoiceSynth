# Smoke test — AUDIO.VoiceSynth

Is `AUDIO.VoiceSynth` deployed? Written by `.apk.scripts/smoke.py` from the module's own shape; what each check means is in that script's header.

← [Wiki home](../README.md)

**❌ FAIL** — 1/3 checks, since 2026-11-05 17:48 EST

| Check | Target | Result | Detail |
|---|---|---|---|
| pushed | origin | ❌ | no upstream branch |
| container | `Worker-VOICE_SYNTH` | ✅ | running, healthy |
| web | [index.html](https://apk.audio/APK%3ASoftapps/AUDIO/AUDIO.VoiceSynth/index.html) | ❌ | HTTPError: HTTP Error 404: Not Found |

Re-run: `python3 .apk.scripts/smoke.py PODS/POD.THIN/Softapps/AUDIO/AUDIO.VoiceSynth`

<!-- smoke:sig 3f4a7458ee26 since 2026-11-05 17:48 EST -->
