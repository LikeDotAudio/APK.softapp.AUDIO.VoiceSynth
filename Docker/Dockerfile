# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
#
# Worker-VOICE_SYNTH — Piper text-to-speech as a worker on the bus.
#   docker compose -f 'PODS/POD.workers/Docker/docker-compose.yml' up -d --build voice-synth
#   docker compose -f 'PODS/POD.THIN/Softapps/AUDIO/AUDIO.VoiceSynth/Docker/docker-compose.yml' up -d --build
#
# THE BUILD CONTEXT IS THIS REPOSITORY (`context: ..` in the compose file beside
#    this one), not the APK.audio root: the root's .dockerignore keeps every
#    PODS/POD.THIN/Softapps/**/*.py out of root-context builds, and a worker
#    builds from its own repository anyway. .dockerignore trims it to SRC/worker.
#
# THE RUNNER BY TAG, as CAPTURE.crawler takes it: apk_plugin_runner and
#    contracts/python from the public APK.plugin.SDK at a tag, the commit checked
#    so a re-pointed tag fails the build, not the bench.
#
# PIPER FROM PyPI, pinned to what the bench runs (youtube-editor/.tts:
#    piper-tts 1.8.0 on onnxruntime 1.31.0). espeak-ng's data ships inside the
#    wheel. NO VOICE IN THE IMAGE: a model is ~115 MB and which ones is config;
#    they are fetched at first start into /voices (the named volume
#    apkaudio_voice-models, or a host folder bound there — see the compose file).

# ---------- the runner, from the SDK ----------
FROM debian:bookworm-slim AS sdk
ARG SDK=https://github.com/LikeDotAudio/APK.plugin.SDK
ARG SDK_TAG=sdk-v2.4
ARG SDK_COMMIT=24496d9ecfd4376c404b71ceb6e05bee8ad805b0
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && git clone --quiet --depth 1 --branch "$SDK_TAG" "$SDK" /sdk \
 && test "$(git -C /sdk rev-parse HEAD)" = "$SDK_COMMIT" \
 && mkdir -p /out \
 && mkdir -p /out/runner \
 && for m in apk_plugin_runner apk_plugin_api apk_plugin_panels; do \
      if [ -d "/sdk/runner/python/$m" ]; then cp -r "/sdk/runner/python/$m" /out/runner/; \
      else cp "/sdk/runner/python/$m.py" /out/runner/; fi; done \
 && find /out/runner -name __pycache__ -prune -exec rm -rf {} + \
 && cp /sdk/runner/python/apk_plugin_health.py /out/ \
 && cp -r /sdk/contracts/python/apkaudio_contracts /out/apkaudio_contracts \
 && rm -rf /out/apkaudio_contracts/__pycache__

# ---------- runtime ----------
FROM python:3.12-slim-bookworm
# /voices is the mount point, owned by the worker: a NEW named volume takes this
# owner, so the first start can write the fetched voices into it.
RUN pip install --no-cache-dir --disable-pip-version-check \
        piper-tts==1.8.0 onnxruntime==1.31.0 paho-mqtt==2.1.0 \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin worker \
 && mkdir -p /voices && chown worker:worker /voices
# The runner as the tag holds it: a module (≤ sdk-v2.4) or the package it became in
# the RUNNER split (DISCOVERY.Engine c6ee212, ROAD-3775) — staged in /out/runner either way.
COPY --from=sdk /out/runner/ /opt/apk/runner/
COPY --from=sdk /out/apkaudio_contracts /opt/apk/runner/apkaudio_contracts
# The healthcheck under the name the compose file calls.
COPY --from=sdk /out/apk_plugin_health.py /usr/local/bin/apk-plugin-health
RUN chmod 755 /usr/local/bin/apk-plugin-health
# agent.toml beside config.ini: the runner reads it there (manifest="agent.toml").
COPY ["SRC/worker/apk_worker_voice_synth.py", "SRC/worker/voice_job.py", "SRC/worker/voices.py", \
      "SRC/worker/config.ini", "SRC/worker/agent.toml", "/opt/apk/voice_synth/worker/"]
# The root is read-only (compose): no .pyc is written; output unbuffered for `docker logs`.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/opt/apk/runner
VOLUME ["/voices"]
# Not root: the worker opens no port and touches no device.
USER worker
WORKDIR /tmp
ENTRYPOINT ["python3", "/opt/apk/voice_synth/worker/apk_worker_voice_synth.py"]
