# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The voice folder: what is in it, and fetching what config.ini asks for.

    <voice_dir>/en_GB-cori-high.onnx         the model (~115 MB, never in git)
    <voice_dir>/en_GB-cori-high.onnx.json    its config: sample rate, language, speakers

A VOICE IS WHAT IS ON DISK. `catalogue()` lists every model whose .onnx and
.onnx.json are both there — the configured ones once fetched, and anything else
a bound host folder holds. Which voices to FETCH is `[voice_synth] voices` in
config.ini, never a list in source; where from is `voice_url_format` (the
rhasspy/piper-voices repository on Hugging Face).

A FETCH IS ATOMIC: each file is written to a hidden `.<name>.part` beside it and
renamed into place only when whole, so a half-downloaded model is never listed,
and a restart picks the fetch up from scratch. A folder the worker cannot write
(a read-only bind of the bench's own voices) is reported, not fatal: the voices
already there still speak.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.request
from typing import Any, Callable, Dict, List, Optional

# Piper's own voice-name rule (piper.download_voices VOICE_PATTERN): language, name, quality.
VOICE_ID = re.compile(r"^(?P<language>(?P<family>[A-Za-z]+)_[A-Za-z0-9]+)-(?P<name>[A-Za-z0-9_]+)-(?P<quality>[A-Za-z0-9_]+)$")
EXTENSIONS = (".onnx.json", ".onnx")      # the small config first: a failed fetch costs little


def parse_id(voice_id: Any) -> Optional[Dict[str, str]]:
    """{id, language, family, name, quality} for a well-formed Piper id, else None."""
    if not isinstance(voice_id, str):
        return None
    m = VOICE_ID.match(voice_id)
    if not m:
        return None
    return {"id": voice_id, **m.groupdict()}


def configured(raw: str) -> List[str]:
    """The comma-separated ids of `voices =`, in order, each once; a malformed one raises."""
    out: List[str] = []
    for part in (raw or "").split(","):
        vid = part.strip()
        if not vid:
            continue
        if parse_id(vid) is None:
            raise ValueError("config.ini [voice_synth] voices: %r is not a Piper voice id "
                             "(<language>-<name>-<quality>, e.g. en_GB-cori-high)" % vid)
        if vid not in out:
            out.append(vid)
    return out


def describe(voice_dir: str, voice_id: str) -> Optional[Dict[str, Any]]:
    """One voice as the `voices` op lists it, read off its .onnx.json; None when not whole."""
    parsed = parse_id(voice_id)
    if parsed is None:
        return None
    model = os.path.join(voice_dir, voice_id + ".onnx")
    conf = model + ".json"
    if not (os.path.isfile(model) and os.path.isfile(conf)):
        return None
    try:
        with open(conf, encoding="utf-8") as handle:
            doc = json.load(handle)
    except (OSError, ValueError):
        return None
    audio = doc.get("audio") or {}
    language = (doc.get("language") or {}).get("code") or parsed["language"]
    speakers = doc.get("speaker_id_map") or {}
    return {
        "id": voice_id,
        "language": language,
        "quality": audio.get("quality") or parsed["quality"],
        "speaker": doc.get("dataset") or parsed["name"],
        "sample_rate": int(audio.get("sample_rate") or 0),
        "num_speakers": int(doc.get("num_speakers") or 1),
        "speakers": sorted(speakers, key=lambda k: speakers[k]) if isinstance(speakers, dict) else [],
    }


def catalogue(voice_dir: str) -> List[Dict[str, Any]]:
    """Every whole voice in the folder, by id."""
    try:
        names = os.listdir(voice_dir)
    except OSError:
        return []
    out = []
    for name in sorted(names):
        if name.startswith(".") or not name.endswith(".onnx"):
            continue
        entry = describe(voice_dir, name[: -len(".onnx")])
        if entry is not None:
            out.append(entry)
    return out


def voice_url(url_format: str, voice_id: str, ext: str) -> str:
    parsed = parse_id(voice_id)
    if parsed is None:
        raise ValueError("%r is not a Piper voice id" % voice_id)
    return url_format.format(ext=ext, **parsed)


def _download(url: str, dest: str, timeout_s: float, opener: Callable = urllib.request.urlopen) -> None:
    part = os.path.join(os.path.dirname(dest), "." + os.path.basename(dest) + ".part")
    try:
        with opener(url, timeout=timeout_s) as response, open(part, "wb") as out:
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
        os.replace(part, dest)
    finally:
        if os.path.exists(part):
            os.unlink(part)


class Fetcher:
    """Fetches the configured voices that are not on disk, once, on its own thread.

    `state()` is {id: "present" | "fetching" | "fetched" | "failed: <why>" | "waiting"},
    which the `voices` op reports so a caller can tell "not yet" from "never"."""

    def __init__(self, voice_dir: str, wanted: List[str], url_format: str, timeout_s: float,
                 opener: Callable = urllib.request.urlopen):
        self.voice_dir = voice_dir
        self.wanted = list(wanted)
        self.url_format = url_format
        self.timeout_s = timeout_s
        self.opener = opener
        self._state: Dict[str, str] = {vid: "waiting" for vid in self.wanted}
        self._lock = threading.Lock()
        self.thread: Optional[threading.Thread] = None

    def _set(self, vid: str, state: str) -> None:
        with self._lock:
            self._state[vid] = state

    def state(self) -> Dict[str, str]:
        with self._lock:
            return dict(self._state)

    def missing(self) -> List[str]:
        return [vid for vid in self.wanted if describe(self.voice_dir, vid) is None]

    def run(self) -> None:
        for vid in self.wanted:
            if describe(self.voice_dir, vid) is not None:
                self._set(vid, "present")
                continue
            self._set(vid, "fetching")
            try:
                os.makedirs(self.voice_dir, exist_ok=True)
                if not os.access(self.voice_dir, os.W_OK):
                    raise OSError("%s is not writable (a read-only bind?)" % self.voice_dir)
                for ext in EXTENSIONS:
                    dest = os.path.join(self.voice_dir, vid + ext)
                    if not os.path.isfile(dest):
                        _download(voice_url(self.url_format, vid, ext), dest, self.timeout_s, self.opener)
                if describe(self.voice_dir, vid) is None:
                    raise ValueError("the fetched files do not read as a voice")
                self._set(vid, "fetched")
                print("🗣️  [voice_synth] fetched %s into %s" % (vid, self.voice_dir))
            except Exception as error:                  # noqa: BLE001 — reported, never fatal
                self._set(vid, "failed: %s" % error)
                print("⚠️  [voice_synth] could not fetch %s: %s" % (vid, error))

    def start(self) -> threading.Thread:
        self.thread = threading.Thread(target=self.run, name="voice_synth-fetch", daemon=True)
        self.thread.start()
        return self.thread
