# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""The voice worker's job, with no broker, no Piper and no file store:
worker/voice_job.handle_job with a fake engine and a fake PUT.

    python3 -m unittest discover -s SRC/tests        (or python3 -m pytest -q SRC/tests)
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.error
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "worker"))
import voice_job  # noqa: E402
import voices  # noqa: E402

CONFIG_INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "worker", "config.ini")


def read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def ini(text):
    """The runner's ini_to_json, restated (the runner is not on the test path)."""
    out, section = {}, ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            out.setdefault(section, {})
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            out.setdefault(section, {})[k.strip()] = v.strip()
    return out


def write_voice(folder, voice_id, rate=22050, speakers=None):
    with open(os.path.join(folder, voice_id + ".onnx"), "wb") as f:
        f.write(b"not a real model")
    lang = voice_id.split("-")[0]
    doc = {"dataset": voice_id.split("-")[1], "audio": {"sample_rate": rate, "quality": voice_id.split("-")[2]},
           "language": {"code": lang, "family": lang.split("_")[0]},
           "num_speakers": len(speakers or {}) or 1, "speaker_id_map": speakers or {}}
    with open(os.path.join(folder, voice_id + ".onnx.json"), "w") as f:
        json.dump(doc, f)


class Chunk:
    def __init__(self, data, rate):
        self.audio_int16_bytes, self.sample_rate, self.sample_width, self.sample_channels = data, rate, 2, 1


class FakeVoice:
    """Piper's surface: one chunk per sentence, 100 frames of 0x0101 each."""

    def __init__(self, path, calls):
        self.path = path
        self.calls = calls
        self.rate = json.loads(read(path + ".json"))["audio"]["sample_rate"]
        self.config = type("C", (), {"sample_rate": self.rate})()

    def synthesize(self, text, conf):
        self.calls.append((os.path.basename(self.path), text, conf))
        for sentence in [s for s in text.split(".") if s.strip()]:
            yield Chunk(b"\x01\x01" * 100, self.rate)


class FakeStore:
    def __init__(self, status=None):
        self.puts = []
        self.status = status

    def url_path(self, name):
        return "/api/files/voice_synth/" + name

    def put(self, name, data, content_type="audio/wav"):
        if self.status:
            raise voice_job.JobError(voice_job._store_refusal("http://Storage-Portal" + self.url_path(name), self.status),
                                     voice_job.P_STORE)
        self.puts.append((name, data, content_type))


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="voices-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        write_voice(self.dir, "en_GB-cori-high")
        write_voice(self.dir, "en_US-ryan-high")
        config = ini(read(CONFIG_INI))
        self.limits = voice_job.settings(config, env={"APK_VOICE_DIR": self.dir})
        self.calls = []
        self.store = FakeStore()
        self.engine = voice_job.Engine(self.dir, 2, loader=lambda p: FakeVoice(p, self.calls),
                                       config_factory=lambda **kw: kw)
        self.worker = voice_job.Worker(self.limits, engine=self.engine, store=self.store)

    def job(self, **body):
        return voice_job.handle_job(json.dumps(body).encode(), self.worker)


class TheConfig(Base):
    def test_config_ini_reads_and_names_the_bench_voices(self):
        self.assertEqual(self.limits["voices"], ["en_GB-cori-high", "en_US-ryan-high"])
        self.assertEqual(self.limits["default_voice"], "en_GB-cori-high")
        self.assertEqual(self.limits["reader_voice"], "en_US-ryan-high")
        self.assertEqual(self.limits["voice_dir"], self.dir, "APK_VOICE_DIR overrides voice_dir")
        self.assertEqual(self.limits["max_wav_bytes"], 128 * 1024 * 1024)
        self.assertEqual(self.limits["file_store_path"], "/api/files/voice_synth/")

    def test_no_voice_is_named_in_source(self):
        self.assertEqual(voice_job.settings({})["voices"], [])
        self.assertEqual(voice_job.settings({})["default_voice"], "")

    def test_a_bad_setting_is_loud(self):
        for bad in ({"max_text_chars": "lots"}, {"max_text_chars": "0"}, {"voices": "cori"},
                    {"file_store_path": "/api/files"}, {"length_scale": "9"}):
            with self.assertRaises(ValueError, msg=bad):
                voice_job.settings({"voice_synth": bad})

    def test_every_config_key_is_declared_read_in_agent_toml(self):
        toml = read(os.path.join(os.path.dirname(CONFIG_INI), "agent.toml"))
        for key in ini(read(CONFIG_INI))["voice_synth"]:
            self.assertIn('"%s"' % key, toml, key)


class TheVoicesOp(Base):
    def test_lists_what_is_on_disk(self):
        write_voice(self.dir, "de_DE-thorsten-medium", rate=16000, speakers={"a": 0, "b": 1})
        open(os.path.join(self.dir, ".en_US-half-high.onnx.part"), "wb").close()
        out = self.job(job_id="v1", op="voices")
        self.assertTrue(out["ok"], out)
        self.assertEqual((out["job_id"], out["tool"], out["error"]), ("v1", "AUDIO.VoiceSynth", None))
        self.assertIsInstance(out["elapsed_ms"], int)
        ids = [v["id"] for v in out["result"]["voices"]]
        self.assertEqual(ids, ["de_DE-thorsten-medium", "en_GB-cori-high", "en_US-ryan-high"])
        cori = out["result"]["voices"][1]
        self.assertEqual(cori, {"id": "en_GB-cori-high", "language": "en_GB", "quality": "high", "speaker": "cori",
                                "sample_rate": 22050, "num_speakers": 1, "speakers": []})
        self.assertEqual(out["result"]["voices"][0]["speakers"], ["a", "b"])
        self.assertEqual(out["result"]["default"], "en_GB-cori-high")
        self.assertEqual(out["result"]["reader"], "en_US-ryan-high")

    def test_a_half_voice_is_not_listed(self):
        os.unlink(os.path.join(self.dir, "en_US-ryan-high.onnx.json"))
        ids = [v["id"] for v in self.job(job_id="v2", op="voices")["result"]["voices"]]
        self.assertEqual(ids, ["en_GB-cori-high"])


class TheSpeakOp(Base):
    def test_speaks_puts_and_answers_the_url(self):
        out = self.job(job_id="s1", text="Hello there. Second sentence.")
        self.assertTrue(out["ok"], out)
        r = out["result"]
        self.assertEqual(r["filename"], "s1.wav")
        self.assertEqual(r["url"], "/api/files/voice_synth/s1.wav")
        self.assertEqual((r["format"], r["sample_rate"], r["voice"]), ("wav", 22050, "en_GB-cori-high"))
        name, data, ctype = self.store.puts[0]
        self.assertEqual((name, ctype), ("s1.wav", "audio/wav"))
        with wave.open(io.BytesIO(data)) as w:
            self.assertEqual((w.getframerate(), w.getnchannels(), w.getsampwidth()), (22050, 1, 2))
            frames = w.getnframes()
        silence = int(22050 * 0.35)
        self.assertEqual(frames, 100 + silence + 100, "two sentences with the configured silence between")
        self.assertAlmostEqual(r["seconds"], round(frames / 22050, 3))

    def test_the_job_sets_voice_pace_and_silence(self):
        out = self.job(job_id="s2", op="speak", text="One. Two.", voice="en_US-ryan-high",
                       length_scale=1.5, sentence_silence=0)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["voice"], "en_US-ryan-high")
        model, text, conf = self.calls[0]
        self.assertEqual((model, conf["length_scale"], conf["speaker_id"]), ("en_US-ryan-high.onnx", 1.5, None))
        with wave.open(io.BytesIO(self.store.puts[0][1])) as w:
            self.assertEqual(w.getnframes(), 200)

    def test_quoted_documents_go_to_the_reader(self):
        out = self.job(job_id="s3", text="She said «The minutes. Read them.» and left.", reader=True)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["result"]["reader"], "en_US-ryan-high")
        self.assertEqual([c[0] for c in self.calls], ["en_GB-cori-high.onnx", "en_US-ryan-high.onnx", "en_GB-cori-high.onnx"])
        self.assertEqual(self.calls[1][1], "The minutes. Read them.")

    def test_speaker_by_name_on_a_multi_speaker_voice(self):
        write_voice(self.dir, "en_US-libritts_r-medium", speakers={"p1": 0, "p2": 1})
        out = self.job(job_id="s4", text="Hi.", voice="en_US-libritts_r-medium", speaker="p2")
        self.assertTrue(out["ok"], out)
        self.assertEqual(self.calls[0][2]["speaker_id"], 1)
        out = self.job(job_id="s5", text="Hi.", voice="en_US-libritts_r-medium", speaker=7)
        self.assertEqual((out["ok"], out["problem"]), (False, "bad_input"))

    def test_the_voice_models_load_once(self):
        loads = []
        self.engine._loader = lambda p: loads.append(p) or FakeVoice(p, self.calls)
        for n in range(3):
            self.assertTrue(self.job(job_id="r%d" % n, text="Again.")["ok"])
        self.assertEqual(len(loads), 1)


class TheRefusals(Base):
    def refused(self, problem, **body):
        out = self.job(**body)
        self.assertFalse(out["ok"], out)
        self.assertIsNone(out["result"])
        self.assertEqual(out["problem"], problem, out["error"])
        self.assertEqual(set(out) >= {"job_id", "tool", "ok", "result", "error", "elapsed_ms"}, True)
        return out

    def test_not_json_and_no_job_id(self):
        out = voice_job.handle_job(b"{nope", self.worker)
        self.assertEqual((out["ok"], out["job_id"], out["problem"]), (False, None, "bad_input"))
        self.refused("bad_input", text="hi")

    def test_an_unknown_op(self):
        self.assertIn("op", self.refused("bad_input", job_id="x", op="sing")["error"])

    def test_no_text(self):
        self.refused("bad_input", job_id="x", text="   ")

    def test_text_over_the_cap(self):
        self.refused("voice_synth_text_too_long", job_id="x", text="a" * (self.limits["max_text_chars"] + 1))

    def test_a_job_over_the_byte_cap_keeps_its_id(self):
        out = voice_job.handle_job(json.dumps({"job_id": "big", "text": "a" * 300000}).encode(), self.worker)
        self.assertEqual((out["job_id"], out["problem"]), ("big", "voice_synth_text_too_long"))

    def test_a_job_id_that_is_not_a_file_name(self):
        for bad in ("../etc", ".hidden", "a/b", "a b", "x" * 129):
            self.refused("bad_input", job_id=bad, text="hi")
        self.assertEqual(self.store.puts, [])

    def test_a_voice_not_on_the_worker(self):
        out = self.refused("voice_synth_voice_missing", job_id="x", text="hi", voice="fr_FR-siwis-medium")
        self.assertIn("en_GB-cori-high", out["error"], "the answer says what is there")
        self.refused("bad_input", job_id="y", text="hi", voice="../../etc/passwd")

    def test_pace_out_of_range(self):
        self.refused("bad_input", job_id="x", text="hi", length_scale=40)
        self.refused("bad_input", job_id="y", text="hi", sentence_silence=-1)
        self.refused("bad_input", job_id="z", text="hi", length_scale="fast")

    def test_piper_failing(self):
        def boom(path):
            raise RuntimeError("onnx went bang")
        self.engine._loader = boom
        self.assertIn("onnx went bang", self.refused("voice_synth_failed", job_id="x", text="hi")["error"])

    def test_store_refusals_are_named(self):
        for status, words in ((404, "voice_synth prefix"), (409, "job_id was used before"), (413, "size cap")):
            self.worker.store = FakeStore(status)
            out = self.refused("voice_synth_store_refused", job_id="j%d" % status, text="hi")
            self.assertIn(words, out["error"])

    def test_no_voice_at_all(self):
        empty = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, empty, True)
        self.worker.limits = dict(self.limits, voice_dir=empty)
        self.refused("voice_synth_voice_missing", job_id="x", text="hi")


class TheRealStore(unittest.TestCase):
    """voice_job.Store against a fake urlopen: the PUT it sends and the refusals it names."""

    def test_put_sends_the_wav_to_the_prefix(self):
        sent = []

        class Response:
            status = 201
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(request, timeout):
            sent.append((request.get_method(), request.full_url, request.data, request.headers, timeout))
            return Response()

        store = voice_job.Store("http://Storage-Portal/", "/api/files/voice_synth/", 5, opener)
        store.put("j1.wav", b"RIFF")
        method, url, data, headers, timeout = sent[0]
        self.assertEqual((method, url, data, timeout), ("PUT", "http://Storage-Portal/api/files/voice_synth/j1.wav", b"RIFF", 5))
        self.assertEqual(headers.get("Content-type"), "audio/wav")

    def test_http_and_network_errors(self):
        def conflict(request, timeout):
            raise urllib.error.HTTPError(request.full_url, 409, "Conflict", {}, None)

        def down(request, timeout):
            raise urllib.error.URLError("Name or service not known")

        for opener, words in ((conflict, "HTTP 409"), (down, "unreachable")):
            with self.assertRaises(voice_job.JobError) as caught:
                voice_job.Store("http://Storage-Portal", "/api/files/voice_synth/", 5, opener).put("a.wav", b"x")
            self.assertIn(words, str(caught.exception))
            self.assertEqual(caught.exception.problem, "voice_synth_store_refused")


class TheFetcher(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fetch-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_fetches_the_missing_from_the_url_format(self):
        asked = []
        doc = json.dumps({"audio": {"sample_rate": 22050, "quality": "high"}, "language": {"code": "en_GB"}}).encode()

        def opener(url, timeout):
            asked.append(url)
            return io.BytesIO(doc if ".onnx.json" in url else b"model")

        fmt = "https://hf.example/{family}/{language}/{name}/{quality}/{id}{ext}"
        f = voices.Fetcher(self.dir, ["en_GB-cori-high"], fmt, 5, opener)
        f.run()
        self.assertEqual(asked, ["https://hf.example/en/en_GB/cori/high/en_GB-cori-high.onnx.json",
                                 "https://hf.example/en/en_GB/cori/high/en_GB-cori-high.onnx"])
        self.assertEqual(f.state(), {"en_GB-cori-high": "fetched"})
        self.assertEqual(sorted(os.listdir(self.dir)), ["en_GB-cori-high.onnx", "en_GB-cori-high.onnx.json"])
        f.run()
        self.assertEqual(len(asked), 2, "a present voice is not fetched again")
        self.assertEqual(f.state(), {"en_GB-cori-high": "present"})

    def test_a_failed_fetch_leaves_no_part_file_and_says_why(self):
        def opener(url, timeout):
            class Broken(io.BytesIO):
                def read(self, n=-1):
                    raise OSError("connection reset")
            return Broken()

        f = voices.Fetcher(self.dir, ["en_US-ryan-high"], "https://x/{id}{ext}", 5, opener)
        f.run()
        self.assertTrue(f.state()["en_US-ryan-high"].startswith("failed: connection reset"))
        self.assertEqual(os.listdir(self.dir), [])

    def test_ids(self):
        self.assertEqual(voices.parse_id("en_US-libritts_r-medium")["name"], "libritts_r")
        self.assertEqual(voices.parse_id("en_US-ryan-x_low")["quality"], "x_low")
        for bad in ("cori", "../x-y-z", "en_GB-cori", None, 3):
            self.assertIsNone(voices.parse_id(bad), bad)
        with self.assertRaises(ValueError):
            voices.configured("en_GB-cori-high, nonsense")


if __name__ == "__main__":
    unittest.main()
