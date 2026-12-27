"""End to end with a fake ComfyUI server and a ready plan: no GPU, no API keys."""
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parable_factory import assemble, code, frames, plan, studio  # noqa: E402

GRAPHS = []


class FakeComfy(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, data):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        if self.path == "/prompt":
            GRAPHS.append(json.loads(body)["prompt"])
            self.send(json.dumps({"prompt_id": str(len(GRAPHS))}).encode())
        else:
            self.send(b'{"name":"up.png"}')

    def do_GET(self):
        if self.path.startswith("/history/"):
            pid = self.path.rsplit("/", 1)[1]
            self.send(json.dumps({pid: {"outputs": {"16": {"images": [{"filename": "a.png"}]}}}}).encode())
        else:
            buf = io.BytesIO()
            sheet = Image.new("RGB", (frames.W, frames.H))
            for k, color in enumerate(["red", "green", "blue", "yellow"]):
                sheet.paste(color, (k % 2 * frames.PANEL_W, k // 2 * frames.PANEL_H,
                                    (k % 2 + 1) * frames.PANEL_W, (k // 2 + 1) * frames.PANEL_H))
            sheet.save(buf, "PNG")
            self.send(buf.getvalue())


class PipelineTest(unittest.TestCase):
    def test_voice_pipeline(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeComfy)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            data = plan.validate({"title": "t", "character": "c", "scenes": [
                {"narration": "আজ শুরু হলো", "seconds": 2, "label": "YEAR 1", "shots": ["a", "b"],
                 "tags": [{"text": "আশ্রয়", "x": .2, "y": .4}]},
                {"narration": "two", "seconds": 2, "shots": ["c"]},
                {"narration": "three", "seconds": 2, "shots": ["d", "e", "f"]}]}, False)
            for i, s in enumerate(data["scenes"]):
                s["voice"] = f"v{i}.mp3"
                subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(out / s["voice"])], check=True)
            (out / "plan.json").write_text(json.dumps(data), encoding="utf-8")
            frames.make(out, frames.Comfy(f"http://127.0.0.1:{server.server_port}"), "model.gguf")
            def director(prompt, check, images=()):
                n = len(images)
                return check({"holds": [1] * n, "fade": 0.1, "zoom": [1, 1.1], "focus": [.5, .5]})

            with mock.patch.object(code.llm, "ask", director):
                code.make(out)
            with Image.open(out / "frames" / "s00_03.png") as last_panel:
                self.assertEqual(last_panel.getpixel((10, 10)), (255, 255, 0))
            self.assertEqual(len(list((out / "work").glob("anim*.mp4"))), 3)
            final = assemble.make(out)
            self.assertEqual(len(GRAPHS), 6)
            self.assertAlmostEqual(plan.duration(final), 6.0, delta=0.15)
        server.shutdown()
        server.server_close()

    def test_antigravity_pictures(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            data = {"title": "t", "character": "c", "scenes": [{"shots": ["a", "b"]}, {"shots": ["c"]}]}
            (out / "plan.json").write_text(json.dumps(data), encoding="utf-8")
            todo = json.loads(studio.jobs(out).read_text(encoding="utf-8"))
            self.assertEqual([j["reference"] for j in todo], [None, todo[0]["file"], todo[0]["file"]])
            self.assertEqual(len(studio.problems(out)), 3)
            Image.new("RGB", (1344, 756)).save(todo[0]["file"])
            self.assertIn("not vertical", studio.problems(out)[0])
            for job in todo:
                Image.new("RGB", (768, 1376)).save(job["file"])
            self.assertEqual(studio.problems(out), [])

    def test_antigravity_may_change_only_shot_texts(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from agy_direct import apply, gateway_env

        env = gateway_env({"LLM_BASE_URL": "http://127.0.0.1:3001/v1", "LLM_API_KEY": "local", "GROQ_API_KEY": "real"})
        self.assertEqual((env["GOOGLE_GEMINI_BASE_URL"], env["GEMINI_API_KEY"]), ("http://127.0.0.1:3001", "local"))
        self.assertNotIn("GROQ_API_KEY", env)
        with self.assertRaises(RuntimeError):
            gateway_env({"GEMINI_API_KEY": "real"})

        data = {"scenes": [{"shots": ["a", "b"], "narration": "n"}]}
        with self.assertRaises(ValueError):
            apply(data, {"scenes": [["only one"]]})
        self.assertEqual(data["scenes"][0]["shots"], ["a", "b"])
        self.assertEqual(apply(data, {"scenes": [["x", "y"]]})["scenes"][0], {"shots": ["x", "y"], "narration": "n"})

    def test_voice_retries_then_switches_for_the_whole_video(self):
        used = []

        class Communicate:
            def __init__(self, text, voice):
                self.text, self.voice = text, voice

            async def save(self, out):
                used.append((self.text, self.voice))
                if self.voice == "a" and self.text == "two":
                    raise OSError("connection closed")

        scenes = [{"narration": "one"}, {"narration": "two"}]
        with mock.patch.dict(sys.modules, {"edge_tts": mock.Mock(Communicate=Communicate)}), \
                mock.patch("time.sleep"):
            plan.narrate(scenes, ["a", "b"], Path("."))
        self.assertEqual(used.count(("two", "a")), len(plan.WAITS) + 1)
        self.assertEqual(used[-2:], [("one", "b"), ("two", "b")])

    def test_song_timing_has_no_drift(self):
        scenes = [{"seconds": 3.0} for _ in range(7)]
        plan.fit(scenes, 47.3)
        self.assertAlmostEqual(sum(s["seconds"] for s in scenes), 47.3, delta=1 / plan.FPS)

    def test_mcp_reply_after_progress_notification(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import wake_gpu_pool as pool

        raw = b'data: {"method":"notifications/progress"}\n\ndata: {"id":2,"result":{"isError":false}}\n'
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.return_value = raw
        reply.__enter__.return_value.headers = {}
        with mock.patch("urllib.request.urlopen", return_value=reply):
            res, _ = pool._colab_http_json("POST", "http://x", {}, {})
        self.assertIn("result", res)
        self.assertEqual(pool.mcp_error(res), "")

    def test_next_best_model_goes_first(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        from run_with_gateway import next_best_first

        def row(name, rank, keys=1):
            return {"canonicalId": name, "intelligenceRank": rank, "keyCount": keys, "enabled": True}

        rows = [row("c", 3), row("a", 1), row("b", 2), row("x-lite", 0), row("nokey", 1, 0)]
        self.assertEqual(next_best_first(rows), ["b", "c", "a"])


if __name__ == "__main__":
    unittest.main()
