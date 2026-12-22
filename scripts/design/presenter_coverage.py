"""画中画/小窗真人覆盖门禁：模板要求 LIVE 小窗常驻时，每个场景都必须有覆盖场景时长的品牌数字人视频。

  python scripts/design/presenter_coverage.py --workdir <wd> [--tolerance 1.0]
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import media_seconds  # noqa: E402


def _norm(s: str) -> str:
    return "".join(str(s or "").split())


def _scene_times(wd: Path, sb: dict):
    scenes = sb.get("scenes") or []
    dur = float((sb.get("meta") or {}).get("duration_s") or sb.get("duration_s") or 0)
    words = wd / "out" / "words.json"
    segs = []
    if words.is_file():
        segs = json.loads(words.read_text(encoding="utf-8")).get("segments") or []
    times, errors = [], []
    for i, sc in enumerate(scenes):
        key = _norm(sc.get("atKey") or "")
        t0 = None
        for sg in segs:
            if key and key in _norm(sg.get("text")):
                t0 = float(sg["start"])
                break
        if t0 is None:
            if i == 0:
                t0 = 0.0
            else:
                errors.append("场景 %s 的 atKey「%s」在 out/words.json 里找不到起点" % (sc.get("id"), sc.get("atKey")))
                t0 = times[-1] if times else 0.0
        times.append(t0)
    out = []
    for i, sc in enumerate(scenes):
        t0 = times[i]
        t1 = times[i + 1] if i + 1 < len(times) else dur
        out.append((sc, t0, t1))
    return out, errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--tolerance", type=float, default=1.0)
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    st_path = wd / "design" / "style-template.json"
    if not st_path.is_file():
        _cli.report(presenter_coverage=True, skipped=True, note="没有 style-template.json，跳过")
        print("没有 design/style-template.json：跳过画中画覆盖检查")
        return
    st = json.loads(st_path.read_text(encoding="utf-8"))
    pip = ((st.get("media_policy") or {}).get("pip") or {})
    if not pip.get("required"):
        _cli.report(presenter_coverage=True, skipped=True, note="模板未要求画中画真人覆盖，跳过")
        print("模板未要求画中画真人覆盖：跳过")
        return
    sb_path = wd / "design" / "storyboard.json"
    if not sb_path.is_file():
        _cli.fail(_cli.NEED_USER, "缺少 design/storyboard.json")
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    timed, errors = _scene_times(wd, sb)
    scenes_report = []
    for sc, t0, t1 in timed:
        sdur = max(0.0, t1 - t0)
        clips = []
        for m in sc.get("media") or []:
            if m.get("kind") != "brand_presenter":
                continue
            p = Path(m.get("path") or "")
            if not p.is_absolute():
                p = wd / p
            if not p.is_file():
                errors.append("场景 %s 的数字人片段不存在：%s" % (sc.get("id"), m.get("path")))
                continue
            clips.append({"path": m.get("path"), "seconds": round(media_seconds(str(p)), 3)})
        got = sum(c["seconds"] for c in clips)
        scenes_report.append({"id": sc.get("id"), "t0": round(t0, 2), "t1": round(t1, 2),
                              "scene_s": round(sdur, 2), "presenter_s": round(got, 2), "clips": clips})
        if sdur > 0 and got < sdur - a.tolerance:
            errors.append(
                "场景 %s（%.2f–%.2fs，%.2fs）品牌数字人覆盖不足：%.2fs，需 ≥ %.2fs；"
                "请为该场景每句口播生成数字人片段并加入 media[]（kind=brand_presenter），禁止静图/循环兜底"
                % (sc.get("id"), t0, t1, sdur, got, max(0.0, sdur - a.tolerance)))
    report = {"pip": pip, "tolerance_s": a.tolerance, "scenes": scenes_report,
              "errors": errors, "valid": not errors}
    _cli.report(**report)
    if errors:
        for e in errors:
            print("  [错误] " + e, file=sys.stderr)
        _cli.fail(_cli.ERROR, "画中画真人口播覆盖校验未通过：%s" % errors[0])
    print("画中画真人口播覆盖校验通过：%d 个场景均有数字人覆盖" % len(scenes_report))


if __name__ == "__main__":
    _cli.run(main)
