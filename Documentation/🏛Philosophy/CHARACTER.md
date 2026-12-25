# Character — AUDIO.VoiceSynth

This worker is careful and talks in plain words. It never leaves a job without an answer.

## What it cares about
* One job in, one answer out. `never raises on input` (`SRC/worker/voice_job.py:30`).
* The bus is not a tape. A WAV moves by URL and never over the bus (`SRC/worker/voice_job.py:21`).
* No voice list in source. `which voices exist is config and the folder` (`SRC/worker/voice_job.py:72`).

## Its voice
Errors are sentences with a way forward, such as `split it` and `send a new one` (`SRC/worker/voice_job.py:340`).
The store refusal table turns numbers into reasons (`SRC/worker/voice_job.py:250`).
The page says `Speaking — job … sent, waiting for the worker…` (`js/app.js:103`).

## Odd choices, and their scars
* The job topic does not retain, because a retained job `runs again on every reconnect` (`SRC/worker/apk_worker_voice_synth.py:15`).
* The worker subscribes on every connect, because a clean session forgets (`SRC/worker/apk_worker_voice_synth.py:16`).
* The reader voice comes from a script that made videos. The «quoted» split is the same as `video.py` (`SRC/worker/voice_job.py:11`).

## A scar in the build
The Dockerfile pins the SDK by tag and commit and checks that they match (`Docker/Dockerfile:31`). The tag is now `sdk-v2.5`, but the commit is the one of `sdk-v2.4`.
