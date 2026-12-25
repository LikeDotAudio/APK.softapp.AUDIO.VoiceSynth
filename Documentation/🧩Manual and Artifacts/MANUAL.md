# Manual — Voice Synth

This manual uses ASD-STE100 Simplified Technical English.

## Purpose
You type text and the worker `Worker-VOICE_SYNTH` speaks it with Piper. The page plays the sound and gives you the WAV file.

![Voice Synth page without a worker](../%F0%9F%93%B8Shots/voice-synth.png)

*The page when no worker answers. The card says why and what to do.*

## Before you start
* The bus broker and the file store (`Storage-Portal`) must run.
* The worker stack of this repository must run.
* The first start downloads the voice models from Hugging Face. Each model is about 115 MB.

## Install and start
1. Open a terminal in the APK.audio folder.
2. Run `docker compose -f PODS/POD.workers/Docker/docker-compose.yml up -d --build`.
3. Open the Launch Pad and select **Voice Synth**.
4. Wait for the text "Ready." on the page.

**CAUTION:** At present the image build stops at the SDK pin check. See the troubleshooting table.

## Screen
A text box with a character counter. Then the lists **Voice** and **«Quotes» in**, the **Length scale** and **Sentence silence** sliders. Then the buttons **Speak** and **Voices**, the player and **Download**.

## Operation
1. Type or paste the text.
2. Select a voice in **Voice**.
3. To read quoted text in a second voice, select it in **«Quotes» in**. Put that text between « and ».
4. Set **Length scale**. A value below 1 is faster.
5. Set **Sentence silence** in seconds.
6. Select **Speak**, or press Ctrl+Enter.
7. Wait. A long text takes longer.
8. Listen, then select **Download** to save the WAV.

## Troubleshooting
| Problem | Cause | Action |
|---|---|---|
| "The voice synth did not answer" | The worker is down or still busy | Check the container, then select Retry. |
| "That voice is not on the voice synth" | The model is not fetched | Wait, or add the id to `config.ini` `voices`. |
| "The text is too long" | More than 20000 characters | Split the text. |
| "The spoken WAV could not be stored" | The file store refused the write | Read the error. A 409 means a reused job id. |
| "No bus" | The page was opened outside the OS | Open it from the APK.audio OS. |
| Image build fails at the SDK stage | The `SDK_TAG` and `SDK_COMMIT` values differ | Set both to the same release in `Docker/Dockerfile`. |

## Limits
* At most 20000 characters in one job.
* At most four jobs wait. The next job gets a busy answer.
* Voice names are Piper ids, such as `en_GB-cori-high`.
* The worker has no network port.
