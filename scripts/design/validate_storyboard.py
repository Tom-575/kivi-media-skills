"""校验 design/storyboard.json：结构、章节、场景类型、atKey 是否在 copy.txt、引擎是否支持。

  python scripts/design/validate_storyboard.py --workdir <wd> [--engine <id>]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from core import project  # noqa: E402
from core import storyboard as sb  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir")
    ap.add_argument("--storyboard")
    ap.add_argument("--engine")
    a = ap.parse_args()
    if not a.workdir and not a.storyboard:
        _cli.fail(_cli.USAGE, "需要 --workdir 或 --storyboard")

    wd = Path(a.workdir).expanduser().resolve() if a.workdir else None
    path = Path(a.storyboard).expanduser() if a.storyboard else wd / "design" / "storyboard.json"
    if not path.is_file():
        _cli.fail(_cli.ERROR, "找不到分镜文件：%s（先按 references/design/guide.md 写分镜）" % path)
    engine_id = a.engine or (project.load_meta(wd).get("engine") if wd else None)
    try:
        data = sb.load_storyboard(path)
    except ValueError as e:
        _cli.fail(_cli.ERROR, "storyboard.json 不是合法 JSON：%s" % e)
    copy_path = (wd / "copy.txt") if wd else None
    errors, warnings = sb.validate(data, engine_id=engine_id, copy_path=copy_path, workdir=wd)
    _cli.report(storyboard=str(path), engine=engine_id, scenes=len(data.get("scenes", [])),
                valid=not errors, errors=errors, warnings=warnings,
                next="分镜通过后出 3 张静帧 + 5 秒样段，停下等用户确认；再运行 pipeline.py pack")
    print("分镜校验：%d 个场景，错误 %d，提醒 %d" % (len(data.get("scenes", [])), len(errors), len(warnings)))
    for x in errors:
        print("  [错误] " + x)
    for x in warnings:
        print("  [提醒] " + x)
    if errors:
        _cli.fail(_cli.ERROR, "分镜校验未通过：%s" % "；".join(errors[:5]))


if __name__ == "__main__":
    _cli.run(main)
