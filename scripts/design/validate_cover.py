"""校验 design/cover.json：必须有图片/截图/视频帧主视觉、至少 3 个动效节拍、禁止纯文字封面。

  python scripts/design/validate_cover.py --workdir <wd> [--json]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402


def validate(data: dict, wd: Path | None = None) -> list[str]:
    errors = []
    if not isinstance(data, dict):
        return ["cover.json 需要是对象"]
    if not data.get("required", True):
        return []
    vs = data.get("visual_source") or {}
    if not isinstance(vs, dict):
        errors.append("visual_source 需要是对象，包含 type/path")
        vs = {}
    typ = str(vs.get("type") or "").lower()
    if typ not in ("image", "screenshot", "video_frame"):
        errors.append("visual_source.type 必须是 image/screenshot/video_frame（禁止纯文字/纯色底封面）")
    path = str(vs.get("path") or "").strip()
    if not path:
        errors.append("visual_source.path 不能为空：封面必须有图片/截图/视频帧")
    elif wd is not None:
        p = Path(path)
        if not p.is_absolute():
            p = wd / p
        if not p.is_file():
            errors.append("visual_source.path 文件不存在：%s" % path)
    motion = data.get("motion") or []
    if not isinstance(motion, list) or len(motion) < 3:
        errors.append("motion 至少 3 个 0-1 秒动效节拍（主视觉/标题/下划线/贴纸/切换等）")
    comp = data.get("composition") or {}
    if not isinstance(comp, dict) or not comp.get("zones"):
        errors.append("composition.zones 不能为空")
    title = data.get("title") or {}
    if not isinstance(title, dict) or not (title.get("main") or title.get("sub")):
        errors.append("title.main 或 title.sub 不能为空")
    forbidden = " ".join(data.get("forbidden") or [])
    for word in ("纯文字封面", "纯色底封面"):
        if word not in forbidden:
            errors.append("forbidden 需要明确写入：%s" % word)
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    path = wd / "design" / "cover.json"
    if not path.is_file():
        _cli.report(cover=str(path), valid=False, errors=["找不到 design/cover.json"])
        _cli.fail(_cli.NEED_USER, "缺少 design/cover.json：按 skills/kivi-cover-reuse/SKILL.md 写封面规格")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        _cli.report(cover=str(path), valid=False, errors=["JSON 解析失败：%s" % exc])
        _cli.fail(_cli.ERROR, "design/cover.json 解析失败")
    errors = validate(data, wd)
    _cli.report(cover=str(path), valid=not errors, errors=errors)
    print("封面校验：错误 %d" % len(errors))
    for e in errors:
        print("  [错误] " + e)
    if errors:
        _cli.fail(_cli.ERROR, "封面校验未通过：%s" % "；".join(errors[:5]))


if __name__ == "__main__":
    _cli.run(main)
