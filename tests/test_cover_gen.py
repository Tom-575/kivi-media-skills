import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_cli(rel, *args, env=None):
    cmd = [sys.executable, str(ROOT / rel), *args, "--json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    lines = r.stdout.rstrip("\n").split("\n")
    data = {}
    if lines and lines[-1].startswith("{"):
        try:
            data = json.loads(lines[-1])
        except ValueError:
            pass
    return r.returncode, data, r.stdout + r.stderr


def fake_png(w, h, size=2048):
    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00"
    data = sig + struct.pack(">I", 13) + b"IHDR" + ihdr
    return data + b"\x00" * max(0, size - len(data))


class FakeImageServer:
    def __init__(self, png_bytes):
        self.png = png_bytes
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                self.rfile.read(length)
                body = json.dumps({"prompt_id": "p1"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path.startswith("/v1/result/"):
                    body = json.dumps({"status": "success", "images": [{"url": "/v1/image/x.png"}]}).encode()
                    ctype = "application/json"
                elif self.path.startswith("/v1/image/"):
                    body = outer.png
                    ctype = "image/png"
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


class CoverGenTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        self.env = dict(os.environ, KIVI_WORKSPACE=str(self.ws), KIVI_IMAGE_BACKEND="")
        self.env.pop("KIVI_COVER_TEMPLATES", None)
        self.env.pop("KIVI_IMAGE_URL", None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_builtin_templates_valid(self):
        code, data, out = run_cli("scripts/cover/cover.py", "validate", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertTrue(data["valid"])
        code, data, out = run_cli("scripts/cover/cover.py", "list", env=self.env)
        self.assertEqual(code, 0, out)
        ids = {t["id"] for t in data["templates"]}
        self.assertTrue({"knowledge-contrast", "tech-news-flash", "product-launch", "cute-mascot"} <= ids)
        idx = json.loads((ROOT / "templates" / "covers" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual({t["id"] for t in idx["templates"]}, ids)

    def test_generate_preview_and_validation(self):
        wd = self.ws / "wd"
        code, data, out = run_cli(
            "scripts/cover/cover.py", "generate", "--template", "tech-news-flash",
            "--title", "GPT-6 正式发布", "--subject", "一块发光的 AI 芯片悬浮在电路板上",
            "--tags", "快讯", "--workdir", str(wd), env=self.env)
        self.assertEqual(code, 0, out)
        self.assertTrue(data["preview"])
        prompt = Path(data["prompt"]).read_text(encoding="utf-8")
        self.assertIn("GPT-6 正式发布", prompt)
        self.assertIn("一块发光的 AI 芯片悬浮在电路板上", prompt)
        self.assertIn("快讯", prompt)
        self.assertNotIn("{{", prompt)
        meta = json.loads(Path(data["cover"]).read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "preview")
        self.assertEqual(meta["aspect"], "16:9")

        # 缺主体 → need_user
        code, _d, _out = run_cli(
            "scripts/cover/cover.py", "generate", "--template", "tech-news-flash",
            "--title", "标题", env=self.env)
        self.assertEqual(code, 5)
        # 标题超长 → need_user
        code, _d, _out = run_cli(
            "scripts/cover/cover.py", "generate", "--template", "tech-news-flash",
            "--title", "这是一个明显超过十八个字上限的特别长的封面主标题",
            "--subject", "主体", env=self.env)
        self.assertEqual(code, 5)

    def test_generate_end_to_end_with_fake_backend(self):
        wd = self.ws / "wd"
        with FakeImageServer(fake_png(1280, 720)) as srv:
            env = dict(self.env, KIVI_IMAGE_BACKEND="comfyui", KIVI_IMAGE_URL="http://127.0.0.1:%d" % srv.port)
            code, data, out = run_cli(
                "scripts/cover/cover.py", "generate", "--template", "knowledge-contrast",
                "--title", "三个技巧提升效率", "--subject", "一位白衬衫年轻男性讲解员",
                "--subtitle", "亲测有效", "--workdir", str(wd), "--yes", env=env)
        self.assertEqual(code, 0, out)
        self.assertFalse(data["preview"])
        img = Path(data["image"])
        self.assertTrue(img.is_file())
        self.assertGreaterEqual(img.stat().st_size, 1024)
        meta = json.loads(Path(data["cover"]).read_text(encoding="utf-8"))
        self.assertEqual(meta["status"], "done")
        self.assertEqual(meta["image"], str(img))

    def test_extract_scaffold(self):
        ref = self.ws / "ref.png"
        ref.write_bytes(fake_png(1280, 720))
        tdir = self.ws / "covers"
        env = dict(self.env, KIVI_COVER_TEMPLATES=str(tdir))
        code, data, out = run_cli(
            "scripts/cover/cover.py", "extract", "--image", str(ref),
            "--id", "my-cover", "--name", "我的封面", env=env)
        self.assertEqual(code, 0, out)
        tpl = json.loads(Path(data["template"]).read_text(encoding="utf-8"))
        self.assertEqual(tpl["status"], "draft")
        self.assertEqual(tpl["source"]["kind"], "reference_image")
        self.assertTrue(Path(data["reference"]).is_file())
        code, _d, out = run_cli("scripts/cover/cover.py", "validate", "my-cover", env=env)
        self.assertEqual(code, 1)
        self.assertIn("prompt.positive", out)


if __name__ == "__main__":
    unittest.main()
