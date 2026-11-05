# Known issues — AUDIO.VoiceSynth

Findings against the built thing, measured.

← [Wiki home](../README.md)

| Found | What | Where |
|---|---|---|
| 2026-11-05 | Until the Storage-Portal nginx allow-list names `voice_synth`, every speak job is spoken and then refused `voice_synth_store_refused` (PUT 404). | DATABASE.server.SQL `SRC/nginx.conf`, the `/api/files/` location |
| 2026-11-05 | onnxruntime 1.31 logs `Failed to persist telemetry device ID; using an in-memory identifier` once per model load: the root is read-only. Harmless. | `docker logs Worker-VOICE_SYNTH` |
| 2026-11-05 | A speak job holds the lane for its whole synthesis; a 20 000-character text keeps the next jobs waiting (four, then `busy`). | `SRC/worker/apk_worker_voice_synth.py` `JobLane` |
