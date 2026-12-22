"""校验 popost 工程：project/video.json + scenes/*.html + 引用素材是否存在。

  python scripts/design/validate_popost.py --workdir <wd>
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import read_json  # noqa: E402


def find_project(wd):
    for cand in (wd / "project", wd / "popost", wd / "package" / "popost"):
        if (cand / "video.json").is_file():
            return cand
    return wd / "project"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    pdir = find_project(wd)
    errors, warnings = [], []
    vj = pdir / "video.json"
    if not vj.is_file():
        _cli.fail(_cli.ERROR, "缺少 popost 工程文件：%s" % vj)
    data = read_json(vj, {}) or {}
    for key in ("version", "canvas", "segments", "tracks"):
        if key not in data:
            errors.append("video.json 缺字段：%s" % key)
    if not data.get("segments"):
        errors.append("video.json segments 为空")
    scenes = sorted((pdir / "scenes").glob("*.html")) if (pdir / "scenes").is_dir() else []
    if not scenes:
        errors.append("缺少 scenes/*.html")
    missing_assets = []
    for sc in scenes:
        text = sc.read_text(encoding="utf-8", errors="replace")
        if not text.strip():
            errors.append("场景为空：%s" % sc.name)
        for m in re.finditer(r'(?:src|href)=["\']([^"\']+)["\']|url\(["\']?([^"\')]+)["\']?\)', text):
            ref = (m.group(1) or m.group(2) or "").strip()
            if not ref or ref.startswith(("http:", "https:", "data:", "#", "blob:")):
                continue
            rel = ref.split("?")[0].split("#")[0]
            for base in (sc.parent, pdir):
                cand = (base / rel).resolve()
                if cand.is_file():
                    break
            else:
                missing_assets.append("%s -> %s" % (sc.name, rel))
    for x in sorted(set(missing_assets)):
        errors.append("场景引用素材不存在：%s" % x)
    for e in errors:
        print("  - %s" % e, file=sys.stderr)
    _cli.report(valid=not errors, project_dir=str(pdir), scenes=len(scenes), errors=errors, warnings=warnings)
    if errors:
        _cli.fail(_cli.ERROR, "popost 工程校验未通过：%s" % errors[0])
    print("popost 工程校验通过：%d 个场景" % len(scenes))


if __name__ == "__main__":
    _cli.run(main)
