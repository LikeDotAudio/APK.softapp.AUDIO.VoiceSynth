# Principles — AUDIO.VoiceSynth

The principles this code keeps, each pointed at the code that keeps it. Ecosystem rules are cited, not copied: [Soft Apps](../../../../../../../Documentation/%F0%9F%8F%9BPhilosophy/Soft%20Apps/readme.Soft%20Apps.md), [Every error carries its way back](../../../../../../../Documentation/%F0%9F%8F%9BPhilosophy/Doctrine/readme.Every%20error%20carries%20its%20way%20back.md), [Inputs, outputs and control are everything](../../../../../../../Documentation/%F0%9F%8F%9BPhilosophy/Doctrine/readme.Inputs%2C%20outputs%20and%20control%20are%20everything.md).

← [Wiki home](../README.md)

| # | Principle | Kept by |
|---|---|---|
| 1 | **A tool is a job on the bus, not an endpoint.** No port; one job in on `voice_synth/outgoing/job`, one result out on `incoming/result`, matched by `job_id`, neither retained. | `Docker/docker-compose.yml` (no `ports:`), `SRC/worker/apk_worker_voice_synth.py` `run_job_agent` |
| 2 | **Audio moves by URL, never over the bus.** The WAV is PUT to the Storage-Portal file store and the answer carries its path; another worker GETs it in-network, a browser through its own origin. | `SRC/worker/voice_job.py` `Store`, `Worker.speak` |
| 3 | **A job is always answered.** Malformed, oversized, unknown voice, Piper failing, the store refusing: `ok: false`, an `error` and a `problem` code, under the job's id when it had one. | `voice_job.handle_job`, `failure`; `SRC/tests/test_voice_job.py` `TheRefusals` |
| 4 | **No voice list in source.** Which voices to fetch, the default and the reader voice are `config.ini [voice_synth]`; what the worker can speak is what is in its folder. | `voice_job.TEXTS` (empty defaults), `voices.catalogue`; test `test_no_voice_is_named_in_source` |
| 5 | **Models are never in git or the image.** Fetched at first start into a named volume (or a bound host folder), atomically through a `.part` file. | `.gitignore`, `.dockerignore`, `voices.Fetcher`, `voices._download` |
| 6 | **The job id is a file name, so it is checked as one.** The store's own segment rule, at most 128; a voice id must be a Piper id before it touches a path. | `voice_job.JOB_ID_FILE`, `voices.VOICE_ID` |
| 7 | **Topics are built, not spelled.** The page builds every topic with `APKContracts.Topics.protocols.topic`; the worker with the runner's `module_outgoing/incoming`. | `js/voiceSynth.js` `topics`; test `no hand-written topic in the page source` |
| 8 | **Every error carries its way back.** The page shows each failure with `APKSoftapp.showProblem(code)`; the five `voice_synth_*` codes are in `contracts/problems/problems.json`. | `js/app.js` `problem`; test `every problem code the page names is in the monorepo catalogue` |
| 9 | **The app says what it is.** `APKSoftapp.describe` lists its inputs, outputs, controls and problems behind the ? button. | `js/app.js` `S.describe` |
