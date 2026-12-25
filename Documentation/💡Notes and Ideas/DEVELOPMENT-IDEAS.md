# Development ideas — AUDIO.VoiceSynth

These ideas are visible in the files and the history. This page is not a plan. Roadmap items are only in the root `roadmap.htm`.

## A tool is a job on the bus
The same envelope serves a person at the page and a video worker. No port is needed.

## The voice pipeline for video
The `reader` field comes from the bench video script (`SRC/worker/voice_job.py:401`). The same worker can narrate and read quoted documents.

## Limits travel with the worker
The page reads its limits from the retained `incoming/api`, so one `config.ini` change reaches both ends (`js/voiceSynth.js:47`).

## Testable engine
`Engine` accepts a loader and a config factory, so a test runs without Piper (`SRC/worker/voice_job.py:171`).
