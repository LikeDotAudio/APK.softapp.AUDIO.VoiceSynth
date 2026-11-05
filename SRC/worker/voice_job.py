# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""One voice job, read once and answered once — the whole tool, with no bus in it.

    job     {"job_id": "<caller's>", "op": "voices"}
            {"job_id": "<caller's>", "op": "speak",            ("speak" when op is absent)
             "text": "Hello.", "voice": "en_GB-cori-high",      (optional: default_voice)
             "length_scale": 1.0, "sentence_silence": 0.35,     (optional: config.ini's)
             "speaker": null,                                   (multi-speaker voices: id or name)
             "reader": null}                                    (true or a voice id: «quoted» text
                                                                 is read in that voice, as video.py)
    result  {"schema": 1, "job_id", "tool", "ok", "result", "error", "elapsed_ms"}
            + "problem": <code in contracts/problems/problems.json> when ok is false
      voices  result = {"voices": [{id, language, quality, speaker, sample_rate,
                                    num_speakers, speakers}],
                        "default": <id>, "reader": <id>, "fetch": {<id>: <state>}}
      speak   result = {"filename": "<job_id>.wav",
                        "url": "/api/files/voice_synth/<job_id>.wav",
                        "format": "wav", "sample_rate", "seconds", "voice"}

THE WAV MOVES BY URL (PROCESSOR.SampleConversion's file store, owner's decision
2026-10-30). The worker PUTs it in-network to
http://Storage-Portal/api/files/voice_synth/<job_id>.wav and the answer carries
the PATH, which a browser reads through its own origin (:8080) and another
worker GETs in-network. The store never overwrites: a 409 is a reused job_id.

So the job_id is a file name, and it must be a safe one: the store's own rule
(one segment of [A-Za-z0-9._-] not starting with a dot), at most 128 long.

`handle_job` never raises on input: a malformed, oversized or failed job is
answered `ok: false` with an `error` and a `problem` code, under its `job_id`
when it had one.
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import wave
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import voices  # noqa: E402

MODULE = "voice_synth"
TOOL = "AUDIO.VoiceSynth"
SCHEMA = 1
OPS = ("speak", "voices")

# The problem codes this worker answers with (contracts/problems/problems.json).
P_BAD_INPUT = "bad_input"
P_TEXT_TOO_LONG = "voice_synth_text_too_long"
P_VOICE_MISSING = "voice_synth_voice_missing"
P_FAILED = "voice_synth_failed"
P_STORE = "voice_synth_store_refused"

# The store's segment rule (nginx.conf /api/files/ location), with a length cap.
JOB_ID_FILE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._-]{0,127}$")
QUOTES = re.compile(r"[«»]")

# Used when config.ini does not say; config.ini's [voice_synth] is the source.
# No voice is named here: which voices exist is config and the folder.
NUMBERS = {
    "max_job_bytes": (int, 256 * 1024),
    "max_text_chars": (int, 20000),
    "max_wav_bytes": (int, 128 * 1024 * 1024),
    "max_loaded_voices": (int, 2),
    "fetch_timeout_s": (float, 900.0),
    "put_timeout_s": (float, 60.0),
    "length_scale": (float, 1.0),
    "length_scale_min": (float, 0.25),
    "length_scale_max": (float, 4.0),
    "sentence_silence": (float, 0.35),
    "sentence_silence_max": (float, 5.0),
}
TEXTS = {
    "voices": "",
    "default_voice": "",
    "reader_voice": "",
    "voice_dir": "/voices",
    "voice_url_format": "",
    "fetch_on_start": "true",
    "file_store_origin": "http://Storage-Portal",
    "file_store_path": "/api/files/voice_synth/",
}


class JobError(Exception):
    """A job refused for a reason the caller can act on, with its problem code."""

    def __init__(self, message: str, problem: str = P_BAD_INPUT):
        super().__init__(message)
        self.problem = problem


def settings(config: Dict[str, Dict[str, str]], env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """[voice_synth] checked: numbers above zero (silence may be zero), ids well formed."""
    env = os.environ if env is None else env
    section = config.get(MODULE) or {}
    out: Dict[str, Any] = {}
    for key, (kind, default) in NUMBERS.items():
        raw = section.get(key)
        try:
            value = kind(str(raw).strip()) if raw is not None else default
        except ValueError:
            raise ValueError("config.ini [%s] %s = %r is not a number" % (MODULE, key, raw))
        if value < 0 or (value == 0 and key != "sentence_silence"):
            raise ValueError("config.ini [%s] %s = %r must be above zero" % (MODULE, key, raw))
        out[key] = value
    for key, default in TEXTS.items():
        out[key] = str(section.get(key, default)).strip()
    out["voices"] = voices.configured(out["voices"])
    for key in ("default_voice", "reader_voice"):
        if out[key] and voices.parse_id(out[key]) is None:
            raise ValueError("config.ini [%s] %s = %r is not a Piper voice id" % (MODULE, key, out[key]))
    if env.get("APK_VOICE_DIR"):
        out["voice_dir"] = env["APK_VOICE_DIR"]
    out["fetch_on_start"] = out["fetch_on_start"].lower() in ("1", "true", "yes", "on")
    if not out["file_store_path"].startswith("/") or not out["file_store_path"].endswith("/"):
        raise ValueError("config.ini [%s] file_store_path = %r must start and end with /" % (MODULE, out["file_store_path"]))
    out["file_store_origin"] = out["file_store_origin"].rstrip("/")
    if not out["length_scale_min"] <= out["length_scale"] <= out["length_scale_max"]:
        raise ValueError("config.ini [%s] length_scale is outside length_scale_min..max" % MODULE)
    if out["sentence_silence"] > out["sentence_silence_max"]:
        raise ValueError("config.ini [%s] sentence_silence is above sentence_silence_max" % MODULE)
    return out


def job_id_of(payload: bytes) -> Any:
    """The `job_id` a job carries, or None — what every answer is filed under."""
    try:
        job = json.loads(payload)
    except Exception:                                   # noqa: BLE001
        return None
    if isinstance(job, dict):
        job_id = job.get("job_id")
        if isinstance(job_id, str) and job_id:
            return job_id
    return None


def failure(job_id: Any, error: str, started: float, problem: str = P_BAD_INPUT) -> Dict[str, Any]:
    """The runner's failure document (`apk_plugin_runner::jobs::failure`) plus `schema`, `problem`."""
    return {"job_id": job_id, "tool": TOOL, "ok": False, "result": None, "error": error,
            "elapsed_ms": int((time.monotonic() - started) * 1000), "schema": SCHEMA, "problem": problem}


def success(job_id: str, result: Dict[str, Any], started: float) -> Dict[str, Any]:
    return {"schema": SCHEMA, "job_id": job_id, "tool": TOOL, "ok": True, "result": result,
            "error": None, "elapsed_ms": int((time.monotonic() - started) * 1000)}


# ------------------------------------------------------------------ the engine

class Engine:
    """Piper (piper-tts 1.8), one PiperVoice per model, the least recent let go.

    `loader(model_path)` returns a voice with `.config.sample_rate` and
    `.synthesize(text, syn_config)` yielding chunks (`.audio_int16_bytes`,
    `.sample_rate`, `.sample_width`, `.sample_channels`) — Piper's own surface,
    so a test hands in a fake and Piper is imported only when a voice is loaded."""

    def __init__(self, voice_dir: str, keep: int, loader: Optional[Callable] = None,
                 config_factory: Optional[Callable] = None):
        self.voice_dir = voice_dir
        self.keep = max(1, int(keep))
        self._loader = loader
        self._config_factory = config_factory
        self._loaded: "OrderedDict[str, Any]" = OrderedDict()

    def _piper(self):
        if self._loader is None or self._config_factory is None:
            from piper import PiperVoice, SynthesisConfig   # the image's piper-tts
            self._loader = self._loader or PiperVoice.load
            self._config_factory = self._config_factory or SynthesisConfig
        return self._loader, self._config_factory

    def voice(self, voice_id: str):
        if voice_id in self._loaded:
            self._loaded.move_to_end(voice_id)
            return self._loaded[voice_id]
        loader, _ = self._piper()
        loaded = loader(os.path.join(self.voice_dir, voice_id + ".onnx"))
        self._loaded[voice_id] = loaded
        while len(self._loaded) > self.keep:
            self._loaded.popitem(last=False)
        return loaded

    def speak(self, voice_id: str, text: str, length_scale: float, speaker_id: Optional[int],
              silence_s: float) -> Tuple[bytes, int, int, int]:
        """(PCM, sample_rate, sample_width, channels) — sentences with `silence_s` between,
        as `piper` on the command line writes them (its --sentence_silence)."""
        voice = self.voice(voice_id)
        _, factory = self._piper()
        conf = factory(speaker_id=speaker_id, length_scale=length_scale)
        rate = int(voice.config.sample_rate)
        width, channels = 2, 1
        gap = b""
        frames: List[bytes] = []
        for i, chunk in enumerate(voice.synthesize(text, conf)):
            rate, width, channels = int(chunk.sample_rate), int(chunk.sample_width), int(chunk.sample_channels)
            if i == 0:
                gap = bytes(int(rate * silence_s) * width * channels)
            else:
                frames.append(gap)
            frames.append(chunk.audio_int16_bytes)
        return b"".join(frames), rate, width, channels


# ------------------------------------------------------------------ the store

class Store:
    """PUT <origin><path><name> — the file store on Storage-Portal, nothing else."""

    def __init__(self, origin: str, path: str, timeout_s: float, opener: Optional[Callable] = None):
        self.origin = origin.rstrip("/")
        self.path = path
        self.timeout_s = timeout_s
        self._open = opener or urllib.request.urlopen

    def url_path(self, name: str) -> str:
        return self.path + name

    def put(self, name: str, data: bytes, content_type: str = "audio/wav") -> None:
        url = self.origin + self.url_path(name)
        request = urllib.request.Request(url, data=data, method="PUT",
                                         headers={"Content-Type": content_type, "Content-Length": str(len(data))})
        try:
            with self._open(request, timeout=self.timeout_s) as response:
                status = getattr(response, "status", 201)
        except urllib.error.HTTPError as error:
            raise JobError(_store_refusal(url, error.code), P_STORE)
        except (urllib.error.URLError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise JobError("PUT %s: the file store is unreachable (%s)" % (url, reason), P_STORE)
        if status not in (200, 201, 204):
            raise JobError(_store_refusal(url, status), P_STORE)


def _store_refusal(url: str, status: int) -> str:
    why = {
        404: "the store has no voice_synth prefix yet (Storage-Portal nginx.conf, the /api/files/ allow-list)",
        409: "a file of that name is already there — the job_id was used before; send a new one",
        401: "the store did not take this worker as in-network",
        403: "the store refused the write",
        413: "the WAV is over the store's size cap",
        405: "the store does not take PUT there",
    }.get(status, "the store answered %d" % status)
    return "PUT %s: HTTP %d — %s" % (url, status, why)


# ------------------------------------------------------------------ the jobs

class Worker:
    """What one job needs: the settings, the voice folder, the engine and the store."""

    def __init__(self, limits: Dict[str, Any], engine: Optional[Engine] = None,
                 store: Optional[Store] = None, fetcher: Optional[voices.Fetcher] = None):
        self.limits = limits
        self.engine = engine or Engine(limits["voice_dir"], limits["max_loaded_voices"])
        self.store = store or Store(limits["file_store_origin"], limits["file_store_path"], limits["put_timeout_s"])
        self.fetcher = fetcher

    # -- voices
    def catalogue(self) -> List[Dict[str, Any]]:
        return voices.catalogue(self.limits["voice_dir"])

    def default_voice(self, available: List[str]) -> Optional[str]:
        wanted = self.limits["default_voice"]
        if wanted in available:
            return wanted
        return available[0] if available else (wanted or None)

    def list_voices(self) -> Dict[str, Any]:
        cat = self.catalogue()
        ids = [v["id"] for v in cat]
        return {"voices": cat, "default": self.default_voice(ids),
                "reader": self.limits["reader_voice"] or None,
                "fetch": self.fetcher.state() if self.fetcher else {}}

    def _voice(self, raw: Any, cat: Dict[str, Dict[str, Any]], what: str) -> Dict[str, Any]:
        if voices.parse_id(raw) is None:
            raise JobError("%s %r is not a Piper voice id (<language>-<name>-<quality>)" % (what, raw))
        if raw not in cat:
            state = (self.fetcher.state() if self.fetcher else {}).get(raw)
            hint = (" (it is being fetched: %s)" % state) if state in ("waiting", "fetching") else \
                   (" (%s)" % state) if state else " (not in config.ini voices, and not in the voice folder)"
            raise JobError("%s %s is not on this worker%s; on it: %s"
                           % (what, raw, hint, ", ".join(sorted(cat)) or "none"), P_VOICE_MISSING)
        return cat[raw]

    # -- speak
    def _number(self, job: Dict[str, Any], key: str, low: float, high: float) -> float:
        raw = job.get(key)
        if raw is None:
            return float(self.limits[key])
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise JobError("%s is a number" % key)
        if not low <= float(raw) <= high:
            raise JobError("%s = %s is outside %s..%s" % (key, raw, low, high))
        return float(raw)

    @staticmethod
    def _speaker(raw: Any, voice: Dict[str, Any]) -> Optional[int]:
        if raw is None:
            return None
        names = voice.get("speakers") or []
        count = int(voice.get("num_speakers") or 1)
        if isinstance(raw, str) and raw in names:
            return names.index(raw)
        if isinstance(raw, bool) or not isinstance(raw, int):
            raise JobError("speaker is a speaker number or name of %s (%s)"
                           % (voice["id"], ", ".join(names) or "it has one speaker"))
        if count <= 1:
            if raw == 0:
                return None
            raise JobError("%s has one speaker; send no speaker" % voice["id"])
        if not 0 <= raw < count:
            raise JobError("speaker %d is outside 0..%d of %s" % (raw, count - 1, voice["id"]))
        return raw

    def speak(self, job_id: str, job: Dict[str, Any]) -> Dict[str, Any]:
        if not JOB_ID_FILE.match(job_id):
            raise JobError("job_id %r names the WAV, so it is letters, digits, . _ - only "
                           "(not starting with a dot), at most 128" % job_id)
        text = job.get("text")
        if not isinstance(text, str) or not text.strip():
            raise JobError("the job has no text to speak")
        if len(text) > self.limits["max_text_chars"]:
            raise JobError("the text is %d characters; at most %d in one job — split it"
                           % (len(text), self.limits["max_text_chars"]), P_TEXT_TOO_LONG)
        cat = {v["id"]: v for v in self.catalogue()}
        voice_id = job.get("voice") or self.default_voice(sorted(cat))
        if voice_id is None:
            state = self.fetcher.state() if self.fetcher else {}
            raise JobError("no voice is on this worker yet (fetch: %s)"
                           % (", ".join("%s %s" % kv for kv in state.items()) or "nothing configured"), P_VOICE_MISSING)
        main = self._voice(voice_id, cat, "voice")
        length_scale = self._number(job, "length_scale", self.limits["length_scale_min"], self.limits["length_scale_max"])
        silence = self._number(job, "sentence_silence", 0.0, self.limits["sentence_silence_max"])
        speaker = self._speaker(job.get("speaker"), main)

        reader_raw = job.get("reader")
        reader = None
        if reader_raw is True:
            reader_raw = self.limits["reader_voice"] or None
            if reader_raw is None:
                raise JobError("reader: true, but config.ini names no reader_voice", P_VOICE_MISSING)
        if reader_raw not in (None, False):
            reader = self._voice(reader_raw, cat, "reader")

        parts = _parts(text) if reader else [(text, False)]
        pcm: List[bytes] = []
        fmt: Optional[Tuple[int, int, int]] = None
        spoken = 0
        for k, (piece, quoted) in enumerate(parts):
            vid = reader["id"] if quoted else main["id"]
            try:
                data, rate, width, channels = self.engine.speak(vid, piece, length_scale,
                                                                None if quoted else speaker, silence)
            except Exception as error:                  # noqa: BLE001
                raise JobError("Piper could not speak with %s: %s: %s" % (vid, type(error).__name__, error), P_FAILED)
            if fmt is None:
                fmt = (rate, width, channels)
            elif fmt != (rate, width, channels):
                raise JobError("the reader %s is %d Hz and the voice %s %d Hz; pick voices of one rate"
                               % (reader["id"], rate, main["id"], fmt[0]))
            if k:
                pcm.append(bytes(int(fmt[0] * silence) * fmt[1] * fmt[2]))
            pcm.append(data)
            spoken += len(data)
        if fmt is None or not spoken:
            raise JobError("Piper produced no audio for this text", P_FAILED)
        rate, width, channels = fmt
        body = b"".join(pcm)
        wav = _wav(body, rate, width, channels)
        if len(wav) > self.limits["max_wav_bytes"]:
            raise JobError("the WAV came to %d bytes; the store takes at most %d — split the text"
                           % (len(wav), self.limits["max_wav_bytes"]), P_TEXT_TOO_LONG)
        filename = job_id + ".wav"
        self.store.put(filename, wav)
        result = {"filename": filename, "url": self.store.url_path(filename), "format": "wav",
                  "sample_rate": rate, "seconds": round(len(body) / float(rate * width * channels), 3),
                  "voice": main["id"]}
        if reader:
            result["reader"] = reader["id"]
        return result


def _parts(text: str) -> List[Tuple[str, bool]]:
    """Narration and «quoted documents», in order — video.py's voice_chunk split."""
    out = []
    for i, piece in enumerate(QUOTES.split(text)):
        if piece.strip(" .,\n\t"):
            out.append((piece.strip(), i % 2 == 1))
    return out


def _wav(pcm: bytes, rate: int, width: int, channels: int) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(width)
        out.setframerate(rate)
        out.writeframes(pcm)
    return buf.getvalue()


def handle_job(payload: bytes, worker: Worker) -> Dict[str, Any]:
    """Answer one job. Always returns a result document; never raises on input."""
    started = time.monotonic()
    if len(payload) > worker.limits["max_job_bytes"]:
        return failure(job_id_of(payload), "the job is %d bytes; at most %d"
                       % (len(payload), worker.limits["max_job_bytes"]), started, P_TEXT_TOO_LONG)
    try:
        job = json.loads(payload)
    except Exception as error:                          # noqa: BLE001
        return failure(None, "the job is not JSON (%s)" % error, started)
    if not isinstance(job, dict):
        return failure(None, "the job is not a JSON object", started)
    job_id = job.get("job_id")
    if not isinstance(job_id, str) or not job_id:
        return failure(None, "the job has no job_id", started)
    op = job.get("op", "speak")
    if op not in OPS:
        return failure(job_id, "op %r is not one of %s" % (op, ", ".join(OPS)), started)
    try:
        result = worker.list_voices() if op == "voices" else worker.speak(job_id, job)
    except JobError as error:
        return failure(job_id, str(error), started, error.problem)
    except Exception as error:                          # noqa: BLE001
        return failure(job_id, "the job failed: %s: %s" % (type(error).__name__, error), started, P_FAILED)
    return success(job_id, result, started)
