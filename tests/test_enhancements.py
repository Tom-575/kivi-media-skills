import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PNG = b"\x89PNG\r\n\x1a\n"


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


def make_brand(root):
    brand = root / "brand"
    (brand / "chibi").mkdir(parents=True)
    (brand / "avatar").mkdir(parents=True)
    (brand / "brand.json").write_text(json.dumps({"id": "fx", "name": "夹具", "channel": "夹具频道"}, ensure_ascii=False),
                                      encoding="utf-8")
    (brand / "theme.json").write_text(json.dumps({
        "tokens": {"bg": "#101010", "ink": "#f5f5f5", "accent": "#22c55e"},
        "fonts": {"title": "sans-serif", "body": "sans-serif"}, "watermark": {}}, ensure_ascii=False),
        encoding="utf-8")
    (brand / "voice.json").write_text(json.dumps({"ref": "ref.wav"}), encoding="utf-8")
    for rel in ("logo_on_light.png", "presenter.png", "chibi/01.png", "avatar/image.png"):
        (brand / rel).write_bytes(PNG)
    (brand / "ref.wav").write_bytes(b"\x00" * 2048)
    return brand


def make_project(root, brand, with_storyboard=True):
    wd = root / "wd"
    (wd / "design").mkdir(parents=True)
    (wd / "assets").mkdir()
    (wd / "copy.txt").write_text("大家好，今天讲一个流程。\n第二句讲关键步骤。\n我们下次见！", encoding="utf-8")
    (wd / "script.json").write_text(json.dumps({"title": "测试", "sentences": ["大家好，今天讲一个流程。"]},
                                                ensure_ascii=False), encoding="utf-8")
    (wd / "meta.json").write_text(json.dumps({"title": "测试", "aspect": "16:9", "fps": 30, "brand": "fx",
                                              "engine": "garden-skills"}, ensure_ascii=False), encoding="utf-8")
    (wd / "assets" / "a0.png").write_bytes(PNG)
    (wd / "assets" / "a1.png").write_bytes(PNG)
    st = {"schema": 3, "template_id": "fixture/demo", "engine_hint": "garden-skills",
          "brand": {"dir": str(brand), "name": "夹具", "tokens": {"bg": "#101010", "ink": "#f5f5f5", "accent": "#22c55e"}},
          "style_tokens": {}, "runtime": {"width": 1920, "height": 1080, "fps": 30}}
    (wd / "design" / "style-template.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    if with_storyboard:
        sb = {"version": 3, "meta": {"title": "测试", "aspect": "16:9", "fps": 30},
              "chapters": [{"id": "00", "name": "开场", "startKey": "大家好"}],
              "scenes": [
                  {"id": "s1", "chapter": "00", "type": "title", "atKey": "大家好",
                   "content": {"title": "零成本流程", "subtitle": "三步搞定"},
                   "media": [{"type": "image", "path": "assets/a0.png", "role": "background"}],
                   "beats": [{"atKey": "大家好", "layer": "media", "primitive": "kenburns", "target": "bg",
                              "ease": "linear", "duration": 3},
                             {"atKey": "大家好", "layer": "main", "primitive": "slam", "target": "title",
                              "ease": "out", "duration": 0.6}]},
                  {"id": "s2", "chapter": "00", "type": "bigNumber", "atKey": "第二句",
                   "content": {"title": "关键步骤", "number": "3"},
                   "media": [{"type": "image", "path": "assets/a1.png", "role": "background"}],
                   "beats": [{"atKey": "第二句", "layer": "media", "primitive": "punch-in", "target": "bg",
                              "ease": "linear", "duration": 3},
                             {"atKey": "第二句", "layer": "main", "primitive": "pop", "target": "number",
                              "ease": "out", "duration": 0.5}]}]}
        (wd / "design" / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
    return wd


class EnhancementsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = dict(os.environ, KIVI_WORKSPACE=str(self.root))
        self.brand = make_brand(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_compile_garden_and_inject_vars(self):
        wd = make_project(self.root, self.brand)
        code, data, out = run_cli("scripts/design/compile_garden.py", "--workdir", str(wd), env=self.env)
        self.assertEqual(code, 0, out)
        pdir = wd / "package" / "garden"
        self.assertTrue((pdir / "index.html").is_file())
        self.assertTrue((pdir / "timeline.js").is_file())
        html = (pdir / "index.html").read_text(encoding="utf-8")
        self.assertIn("window.render", html)
        self.assertIn("零成本流程", html)
        # 占位符注入：在工程目录写一个带变量的文件，确认 --dir package 能解析并写回
        (pdir / "probe.txt").write_text("品牌={{brand.name}} 背景={{brand.tokens.bg}}", encoding="utf-8")
        code, data, out = run_cli("scripts/design/inject_vars.py", "--workdir", str(wd), "--dir", "package",
                                  env=self.env)
        self.assertEqual(code, 0, out)
        self.assertIn("品牌=夹具", (pdir / "probe.txt").read_text(encoding="utf-8"))
        # 未解析变量必须失败
        (pdir / "bad.txt").write_text("{{brand.not_exist_key}}", encoding="utf-8")
        code, data, out = run_cli("scripts/design/inject_vars.py", "--workdir", str(wd), "--dir", "package",
                                  env=self.env)
        self.assertNotEqual(code, 0, out)

    def test_popost_summary_mapping(self):
        sys.path.insert(0, str(ROOT / "scripts" / "style"))
        import popost_analysis  # noqa: E402
        measure = {
            "source": {"fps": 30, "duration": 10, "frames": 300},
            "boundaries": [{"kind": "cut", "start": 30, "end": 30}, {"kind": "fade", "start": 90, "end": 105}],
            "motion": {"amount": [0.1, 0.3, 0.2]},
            "shots": [
                {"start": 0, "end": 90, "camera": {"kind": "still"}, "palette": [{"hex": "#112233", "share": 0.6}],
                 "events": [{"start": 10, "end": 25, "kind": "appear", "how": "scale", "ease": "out", "box": [0, 0, .2, .2]}]},
                {"start": 90, "end": 300, "camera": {"kind": "zoom", "zoomPerS": 0.02},
                 "palette": [{"hex": "#445566", "share": 0.4}], "events": []},
            ],
        }
        s = popost_analysis.summarize_measure(measure)
        self.assertEqual(s["shots"], 2)
        self.assertEqual(s["boundary_kinds"], {"cut": 1, "fade": 1})
        self.assertEqual(s["events"], 1)
        self.assertEqual(s["camera_kinds"], {"still": 1, "zoom": 1})
        self.assertAlmostEqual(s["motion_mean"], 0.2, places=3)
        self.assertEqual(s["palette"][0][0], "#112233")

    def test_template_replay(self):
        code, data, out = run_cli("scripts/style/replay_check.py", "weekly-ai-roundup/ai-fengxiangbiao", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertTrue(data.get("ok"), out)
        self.assertEqual(data.get("engine"), "garden-skills")

    def test_fidelity_skipped_without_reference(self):
        wd = make_project(self.root, self.brand)
        (wd / "package" / "out").mkdir(parents=True)
        (wd / "package" / "out" / "main.mp4").write_bytes(b"\x00" * 64)
        code, data, out = run_cli("scripts/design/fidelity_gate.py", "--workdir", str(wd),
                                  "--video", str(wd / "package" / "out" / "main.mp4"), env=self.env)
        self.assertEqual(code, 0, out)
        self.assertTrue(data.get("skipped"), out)


if __name__ == "__main__":
    unittest.main()
