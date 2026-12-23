import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "style"))
import style  # noqa: E402
from core import storyboard  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n"


class RealMaterialPolicyTest(unittest.TestCase):
    def test_dominant_detection(self):
        self.assertTrue(style._is_real_material_dominant("实拍/新闻画面/截图/图表约 85%，演播室口播约 15%"))
        self.assertTrue(style._is_real_material_dominant("截图为主，少量图形"))
        self.assertFalse(style._is_real_material_dominant("插画情景与纸卡为主（约 65%），真实证据截图辅助（约 25%）"))
        self.assertFalse(style._is_real_material_dominant("生成抽象图形与 UI 动效约 95%"))

    def test_policy_requires_collected_and_real_source(self):
        t = {
            "asset_manifest": [
                {"id": "vis", "kind": "generated_video", "required": True, "spec": "生成主视觉"},
            ],
            "material_brief": {"sources": ["本地图像生成服务", "官方页面"]},
            "generation_policy": {"allowed": ["本地图像生成"], "limits": "生成主视觉"},
        }
        errs = style.validate_real_material_policy(t, "实拍/截图约 85%，口播 15%")
        blob = "；".join(errs)
        self.assertIn("collected_", blob)
        self.assertIn("sources[0]", blob)
        self.assertIn("limits", blob)

    def test_policy_passes_with_collected(self):
        t = {
            "asset_manifest": [
                {"id": "ev", "kind": "collected_screenshot", "required": True, "spec": "官方页面截图，带来源标注"},
                {"id": "g", "kind": "generated_video", "required": False, "spec": "兜底概念图"},
            ],
            "material_brief": {"sources": ["官方页面与权威报道截图", "本地图像生成服务"]},
            "generation_policy": {"allowed": ["公开截图", "本地图像生成（兜底）"], "limits": "生成素材 ≤ 30%，仅作兜底"},
        }
        self.assertEqual(style.validate_real_material_policy(t, "实拍/截图约 85%，口播 15%"), [])
        self.assertEqual(style.validate_asset_manifest(t), [])

    def test_collected_spec_requires_attribution(self):
        t = {"asset_manifest": [{"id": "ev", "kind": "collected_screenshot", "required": True, "spec": "16:9 截图"}]}
        errs = style.validate_asset_manifest(t)
        self.assertTrue(any("来源链" in e for e in errs), errs)

    def _storyboard(self, path):
        return {
            "version": 3,
            "meta": {"title": "测试", "aspect": "16:9", "fps": 30},
            "chapters": [{"id": "00", "name": "开场", "startKey": "大家好"}],
            "scenes": [{
                "id": "s1", "chapter": "00", "type": "title", "atKey": "大家好",
                "content": {"title": "测试", "subtitle": "副标题"},
                "media": [{"type": "screenshot", "path": path, "role": "evidence", "kind": "collected_screenshot"}],
                "beats": [
                    {"atKey": "大家好", "layer": "media", "primitive": "kenburns", "target": "bg", "ease": "linear", "duration": 3},
                    {"atKey": "大家好", "layer": "main", "primitive": "slam", "target": "title", "ease": "out", "duration": 0.6},
                ],
            }],
        }

    def test_storyboard_collected_requires_research_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            (wd / "copy.txt").write_text("大家好，今天讲一个流程。", encoding="utf-8")
            (wd / "assets").mkdir()
            (wd / "assets" / "a.png").write_bytes(PNG)
            errs, _ = storyboard.validate(self._storyboard("assets/a.png"), engine_id="garden-skills",
                                          copy_path=wd / "copy.txt", workdir=wd)
            self.assertTrue(any("assets/research/" in e for e in errs), errs)

            # 放进 research 但没有 manifest
            shot = wd / "assets" / "research" / "batch1" / "item" / "screenshots"
            shot.mkdir(parents=True)
            (shot / "s1.png").write_bytes(PNG)
            rel = "assets/research/batch1/item/screenshots/s1.png"
            errs, _ = storyboard.validate(self._storyboard(rel), engine_id="garden-skills",
                                          copy_path=wd / "copy.txt", workdir=wd)
            self.assertTrue(any("manifest.json" in e for e in errs), errs)

            # 补 manifest 后通过
            (wd / "assets" / "research" / "batch1" / "manifest.json").write_text(json.dumps({
                "batch": "batch1",
                "items": [{"id": "item", "source_name": "官方页面", "original_url": "https://example.com",
                           "screenshots": ["screenshots/s1.png"]}],
            }, ensure_ascii=False), encoding="utf-8")
            errs, _ = storyboard.validate(self._storyboard(rel), engine_id="garden-skills",
                                          copy_path=wd / "copy.txt", workdir=wd)
            self.assertFalse(any("collected_screenshot" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
