import json
import os
import subprocess
import sys
import tempfile
import unittest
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


class FrameworkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name)
        self.env = dict(os.environ, KIVI_WORKSPACE=str(self.ws))
        self.copy = self.ws / "draft.txt"
        self.copy.write_text("大家好，我是 Kivi。\n今天分享一个零成本做视频的流程。\n我们下次见！", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_pipeline_flow(self):
        code, data, out = run_cli("scripts/pipeline.py", "init", "--title", "测试",
                                  "--copy", str(self.copy), env=self.env)
        self.assertEqual(code, 0, out)
        wd = Path(data["workdir"])
        self.assertTrue((wd / "copy.txt").is_file())

        code, data, out = run_cli("scripts/pipeline.py", "script", "--workdir", str(wd), env=self.env)
        self.assertEqual(code, 5, out)
        self.assertEqual(data.get("gate"), "copy")

        code, data, out = run_cli("scripts/pipeline.py", "script", "--workdir", str(wd),
                                  "--approve", "文案可以", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertTrue((wd / "copy.sha256").is_file())
        self.assertTrue((wd / "script.json").is_file())

        brand = self.ws / "brands" / "kivi"
        code, data, out = run_cli("scripts/brand/check_brand.py", "--init",
                                  "--brand", str(brand), "--name", "Kivi", env=self.env)
        self.assertEqual(code, 0, out)
        (brand / "presenter.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand / "avatar" / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand / "chibi" / "01.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand / "logo_on_light.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand / "logo_on_dark.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (brand / "ref.wav").write_bytes(b"\x00" * 2048)
        vj = json.loads((brand / "voice.json").read_text(encoding="utf-8"))
        vj["ref"] = "ref.wav"
        (brand / "voice.json").write_text(json.dumps(vj, ensure_ascii=False), encoding="utf-8")
        code, data, out = run_cli("scripts/brand/check_brand.py", "--brand", str(brand), "--freeze", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertTrue(data.get("frozen"))

        code, data, out = run_cli("scripts/pipeline.py", "brand", "--workdir", str(wd),
                                  "--brand", "kivi", env=self.env)
        self.assertEqual(code, 0, out)

        (wd / "assets").mkdir(exist_ok=True)
        (wd / "assets" / "title.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        sb = {
            "version": 1,
            "meta": {"title": "测试", "aspect": "16:9", "fps": 30},
            "style": {"pack": "cream-mint"},
            "chapters": [{"id": "00", "name": "开场", "startKey": "大家好"}],
            "scenes": [
                {"id": "s01", "chapter": "00", "type": "title", "atKey": "零成本",
                 "content": {"text": "零成本", "image": "assets/title.png"}},
                {"id": "s02", "chapter": "00", "type": "presenter", "atKey": "我们下次见", "content": {}},
            ],
            "captions": {"source": "avatar/words_final.json", "keywords": []},
            "audio": {"voice": "avatar/voice_final.wav"},
        }
        (wd / "design").mkdir(exist_ok=True)
        (wd / "design" / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        style_md = """# STYLE.md · 测试

## 1. 风格
- 风格标识：测试风格
- 风格禁忌：无

## 2. 规格与品牌
- 品牌：Kivi（kivi）· 主题 `cream-mint`
- 配色与字体：读 theme.json
- 规格：16:9 · 1920×1080 · 30fps

## 3. 版式分区与常驻框架
- 分区：全屏；字幕带 底部 16%；品牌位 左上；安全区 safeBottom 0.16
- 人物站位：无
- 字幕：位置 y=920 · 字号 36px · 每行 ≤ 16 字 · 单行 · 白字黑描边
- 品牌位：
  - logo：开场 · 左上 · 高 48px · 边距 24px
  - 水印：右下 · 44px · 透明度 0.5
  - 片尾落版：品牌卡
- 常驻元素：无

## 4. 全局运动语法
- 画法：贴纸卡片
- 上屏文字：每屏 ≤ 12 字
- 素材动态：静图推拉
- 素材生成：真实截图
- 转场：硬切
- 文字与数字动效：弹入 · 触发 口播句 · 起止 缩小→正常
- 节奏：镜头随章节切换；每章 1 场

## 5. 分章画面
- **开场**（00）｜起句「大家好」
  - 画面：标题卡 → 主视觉
  - 动效：同全局
  - 素材：无
"""
        (wd / "design" / "STYLE.md").write_text(style_md, encoding="utf-8")
        code, data, out = run_cli("scripts/pipeline.py", "design", "--workdir", str(wd), env=self.env)
        self.assertEqual(code, 0, out)

        code, data, out = run_cli("engines/remotion-sticker/adapter.py", "plan", "--workdir", str(wd), env=self.env)
        self.assertEqual(code, 0, out)

        code, data, out = run_cli("scripts/engines.py", "list", env=self.env)
        self.assertEqual(code, 0, out)
        ids = {e["id"] for e in data["engines"]}
        self.assertIn("whiteboard-teacher", ids)
        self.assertIn("garden-skills", ids)

        code, data, out = run_cli("scripts/status.py", "--workdir", str(wd), env=self.env)
        self.assertEqual(code, 0, out)
        self.assertEqual(data["stage"], "voice")

    def test_defaults_and_engine_install(self):
        code, data, out = run_cli("scripts/config.py", "show", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertEqual(data["config"]["tts"]["backend"], "edge")
        self.assertEqual(data["config"]["image"]["backend"], "")
        self.assertEqual(data["config"]["video"]["backend"], "")

        code, data, out = run_cli("scripts/config.py", "set", "tts.backend", "qwen3tts", env=self.env)
        self.assertEqual(code, 0, out)
        code, data, out = run_cli("scripts/config.py", "get", "tts.backend", env=self.env)
        self.assertEqual(data["value"], "qwen3tts")

        code, data, out = run_cli("scripts/engines.py", "install", "web-video-presentation", env=self.env)
        self.assertEqual(code, 0, out)
        self.assertEqual(data["installed"][0]["status"], "builtin")

    def test_storyboard_lint(self):
        sb = {"version": 1, "meta": {"title": "x", "aspect": "16:9", "fps": 30},
              "chapters": [{"id": "00", "name": "开场", "startKey": "不存在的句子"}],
              "scenes": [{"id": "s01", "chapter": "99", "type": "nope", "atKey": "也没有", "content": {}}]}
        p = self.ws / "sb.json"
        p.write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        code, data, out = run_cli("scripts/design/validate_storyboard.py", "--storyboard", str(p), env=self.env)
        self.assertNotEqual(code, 0)
        self.assertTrue(data.get("errors"))


if __name__ == "__main__":
    unittest.main()
