import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import brand as brand_assets, variables  # noqa: E402
from test_framework import run_cli  # noqa: E402

import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("brand_check", ROOT / "scripts" / "brand" / "check_brand.py")
_bc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_bc)
compute_hash = _bc.compute_hash

PNG = b"\x89PNG\r\n\x1a\n"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def make_structured_brand(root):
    b = root / "brands" / "lazy_cat"
    write_json(b / "brand.json", {"id": "lazy_cat", "name": "LazyCat"})
    write_json(b / "theme.json", {"tokens": {"bg": "#fff"}, "fonts": {"title": "Noto Sans SC 900"}})
    (b / "style.md").write_text("# 规范\n", encoding="utf-8")
    for rel in ("logo_on_light.png", "logo_on_dark.png"):
        (b / rel).write_bytes(PNG)
    write_json(b / "characters" / "index.json", {
        "default": "female",
        "items": {"female": {"name": "女KIVI"}, "male": {"name": "男KIVI"}},
    })
    for cid in ("female", "male"):
        d = b / "characters" / cid
        (d / "avatar").mkdir(parents=True)
        (d / "presenter.png").write_bytes(PNG)
        (d / "avatar" / "image.png").write_bytes(PNG)
        (d / "ref.wav").write_bytes(b"\x00" * 2048)
        write_json(d / "voice.json", {"backend": "qwen3tts", "mode": "clone",
                                      "ref": "ref.wav", "seed": 29 if cid == "female" else 42})
    write_json(b / "chibi" / "index.json", {"default": "kiviq", "items": {"kiviq": {"name": "KIVIQ版"}}})
    (b / "chibi" / "kiviq").mkdir(parents=True)
    (b / "chibi" / "kiviq" / "00_mascot.png").write_bytes(PNG)
    return b


class BrandVariantsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.brand = make_structured_brand(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_resolve_defaults_and_override(self):
        char = brand_assets.resolve_character(self.brand)
        self.assertEqual(char["id"], "female")
        self.assertEqual(char["presenter"], (self.brand / "characters" / "female" / "presenter.png").resolve())
        self.assertEqual(char["voice"], (self.brand / "characters" / "female" / "voice.json").resolve())

        male = brand_assets.resolve_character(self.brand, "male")
        self.assertEqual(male["id"], "male")
        self.assertEqual(male["presenter"], (self.brand / "characters" / "male" / "presenter.png").resolve())

        chibi = brand_assets.resolve_chibi(self.brand)
        self.assertEqual(chibi["id"], "kiviq")
        self.assertEqual([p.name for p in chibi["files"]], ["00_mascot.png"])

        with self.assertRaises(ValueError):
            brand_assets.resolve_character(self.brand, "nobody")
        with self.assertRaises(ValueError):
            brand_assets.resolve_chibi(self.brand, "nobody")

    def test_brand_context_switches_with_meta(self):
        ctx = variables.brand_context(self.brand)
        self.assertEqual(ctx["brand.character"], "female")
        self.assertEqual(ctx["brand.presenter"], "characters/female/presenter.png")
        self.assertEqual(ctx["brand.voice"]["ref"], str((self.brand / "characters" / "female" / "ref.wav").resolve()))
        self.assertEqual(ctx["brand.chibi"], ["chibi/kiviq/00_mascot.png"])
        self.assertEqual(ctx["brand.chibi_variant"], "kiviq")

        wd = self.root / "proj"
        write_json(wd / "meta.json", {"character": "male"})
        ctx = variables.brand_context(self.brand, wd)
        self.assertEqual(ctx["brand.character"], "male")
        self.assertEqual(ctx["brand.presenter"], "characters/male/presenter.png")
        self.assertEqual(ctx["brand.voice"]["seed"], 42)

    def test_check_and_freeze_structured_brand(self):
        env = dict(os.environ, KIVI_WORKSPACE=str(self.root))
        code, data, out = run_cli("scripts/brand/check_brand.py", "--brand", str(self.brand), "--freeze", env=env)
        self.assertEqual(code, 0, out)
        self.assertTrue(data.get("frozen"))
        self.assertEqual([c["id"] for c in data.get("characters", [])], ["female", "male"])
        self.assertTrue(data["characters"][0]["default"])
        self.assertEqual(data["chibi"], 1)

    def test_hash_tracks_character_assets(self):
        h1 = compute_hash(self.brand)
        (self.brand / "characters" / "male" / "presenter.png").write_bytes(PNG + b"x")
        self.assertNotEqual(h1, compute_hash(self.brand))


if __name__ == "__main__":
    unittest.main()
