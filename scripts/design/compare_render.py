"""成片对照验收：测成片时长/画幅/静止段/运动量，并与参考片 shots.json 的节奏/运动量对比。

  python scripts/design/compare_render.py --workdir <wd> [--video package/out/main.mp4]
        [--reference <参考片分析目录或 shots.json>] [--min-motion 0.004] [--json]

检查项：
- 画幅与 meta.aspect 一致；
- 成片存在全局静止段（>=1s 帧间差 < min-motion）→ 报出时间段，静止窗口占比过高直接失败；
- 黑帧/空画面段；
- 提供参考片分析时：中位镜头时长、切点密度、中位运动量不得明显低于参考（默认 >= 参考的 40%）。
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from core import project  # noqa: E402


def find_ffmpeg():
    import shutil
    if shutil.which("ffmpeg"):
        return shutil.which("ffmpeg")
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def probe_ffmpeg(ffmpeg, video):
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", video], capture_output=True, text=True, encoding="utf-8", errors="replace")
    err = r.stderr or ""
    import re
    vm = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", err)
    dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    w, h = (int(vm[1]), int(vm[2])) if vm else (0, 0)
    d = int(dur[1]) * 3600 + int(dur[2]) * 60 + float(dur[3]) if dur else 0.0
    return {"width": w, "height": h, "duration_s": round(d, 2)}


def measure_motion(ffmpeg, video, sw=160, sample_fps=15):
    import numpy as np
    sh = max(2, int(round(sw * 9.0 / 16.0 / 2.0)) * 2)
    r = subprocess.run(
        [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", video, "-an",
         "-vf", "fps=%d,scale=%d:-2,format=gray" % (sample_fps, sw), "-f", "rawvideo", "-"],
        capture_output=True)
    raw = r.stdout or b""
    frame_bytes = sw * sh
    if len(raw) < frame_bytes * 2:
        return None
    frames = np.frombuffer(raw, dtype=np.uint8)[: (len(raw) // frame_bytes) * frame_bytes].reshape(-1, sh, sw).astype(np.float32)
    lumas = frames.reshape(len(frames), -1).mean(axis=1) / 255.0
    diffs = np.abs(frames[1:] - frames[:-1]).mean(axis=(1, 2)) / 255.0
    ts = (np.arange(len(diffs)) + 1) / sample_fps
    return {"sample_fps": sample_fps, "times": ts, "diffs": diffs, "lumas": lumas}


def still_windows(ts, diffs, min_motion=0.004, min_len=1.0):
    out = []
    start = None
    for t, d in zip(ts, diffs):
        if d < min_motion:
            if start is None:
                start = t
        else:
            if start is not None and float(t) - float(start) >= min_len:
                out.append([round(float(start), 2), round(float(t), 2)])
            start = None
    if start is not None and float(ts[-1]) - float(start) >= min_len:
        out.append([round(float(start), 2), round(float(ts[-1]), 2)])
    return out


def load_reference(arg):
    p = Path(arg).expanduser().resolve()
    if p.is_dir():
        if (p / "shots.json").is_file():
            p = p / "shots.json"
        elif (p / "analysis.json").is_file():
            p = p / "analysis.json"
        else:
            return None
    if not p.is_file():
        return None
    data = json.loads(p.read_text(encoding="utf-8"))
    shots = data.get("shots") or []
    cuts = data.get("cuts") or {}
    agg = data.get("motion_aggregate") or data.get("aggregate") or {}
    motions = [s.get("motion_amount", 0.0) for s in shots if s.get("motion_amount") is not None]
    motions.sort()
    med_motion = agg.get("median_frame_motion") or (round(motions[len(motions) // 2], 4) if motions else agg.get("median_motion"))
    dur = data.get("duration_s")
    if isinstance(cuts, list):
        per_min = round(len(cuts) / (dur / 60.0), 1) if dur else None
        med_shot = None
    else:
        med_shot = cuts.get("median_shot_s")
        per_min = cuts.get("per_min")
    if med_shot is None and shots:
        ds = sorted(s.get("duration_s", 0.0) for s in shots)
        med_shot = round(ds[len(ds) // 2], 2)
    return {"path": str(p), "median_shot_s": med_shot, "cuts_per_min": per_min, "median_motion": med_motion}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir")
    ap.add_argument("--video")
    ap.add_argument("--reference")
    ap.add_argument("--min-motion", type=float, default=0.004)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if not a.workdir:
        _cli.fail(_cli.USAGE, "需要 --workdir")
    wd = Path(a.workdir).expanduser().resolve()
    video = Path(a.video).expanduser().resolve() if a.video else wd / "package" / "out" / "main.mp4"
    if not video.is_file():
        _cli.fail(_cli.ERROR, "找不到成片：%s" % video)
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        _cli.fail(_cli.DEPS, "找不到 ffmpeg")
    meta = project.load_meta(wd)
    info = probe_ffmpeg(ffmpeg, video)
    errors, warnings = [], []
    if meta.get("aspect") == "9:16" and info["width"] > info["height"]:
        errors.append("画幅方向与 meta.aspect=9:16 不一致：成片 %dx%d" % (info["width"], info["height"]))
    if meta.get("aspect") == "16:9" and info["height"] > info["width"]:
        errors.append("画幅方向与 meta.aspect=16:9 不一致：成片 %dx%d" % (info["width"], info["height"]))
    m = measure_motion(ffmpeg, video)
    if not m:
        _cli.fail(_cli.ERROR, "无法从成片解出足够帧做运动检测")
    import numpy as np
    diffs, ts, lumas = m["diffs"], m["times"], m["lumas"]
    median_motion = round(float(np.median(diffs)), 4)
    still = still_windows(ts, diffs, a.min_motion, 1.0)
    total_still = round(sum(b - a0 for a0, b in still), 2)
    still_share = round(total_still / max(info["duration_s"], 0.1), 3)
    black_windows = still_windows(ts, lumas[1:], 0.03, 0.5)
    if still_share > 0.35:
        errors.append("成片静止段占比 %.0f%%（%d 段，共 %.1fs），超过 35%%：给静图/卡片补 kenburns/punch-in 或叙事动效" % (
            still_share * 100, len(still), total_still))
    elif still_share > 0.2:
        warnings.append("成片静止段占比 %.0f%%（%d 段，共 %.1fs）：检查是否缺少素材层运动" % (still_share * 100, len(still), total_still))
    if black_windows:
        warnings.append("检测到暗/黑画面段：%s" % black_windows[:5])
    ref = load_reference(a.reference) if a.reference else None
    if ref:
        if ref.get("median_motion") and median_motion < ref["median_motion"] * 0.4:
            errors.append("成片中位运动量 %.4f 不足参考 %.4f 的 40%%：补素材层运动与叙事动效" % (median_motion, ref["median_motion"]))
        ref_shot = ref.get("median_shot_s")
        if ref_shot and ref_shot > 0:
            # 用切点数估算成片节奏
            cand_cuts = int((diffs > max(a.min_motion * 3, 0.02)).sum())
            cand_shot = round(info["duration_s"] / max(cand_cuts + 1, 1), 2)
            if cand_shot > ref_shot * 2.2:
                warnings.append("节奏偏慢：成片平均镜头约 %.2fs，参考中位 %.2fs（参考节奏更快）" % (cand_shot, ref_shot))
        else:
            cand_cuts, cand_shot = None, None
    else:
        cand_cuts, cand_shot = None, None
    report = {
        "video": str(video), "width": info["width"], "height": info["height"], "duration_s": info["duration_s"],
        "median_motion": median_motion, "still_windows": still, "still_seconds": total_still,
        "still_share": still_share, "dark_windows": black_windows,
        "reference": ref, "candidate_avg_shot_s": cand_shot,
        "errors": errors, "warnings": warnings, "ok": not errors,
    }
    out = wd / "design" / "render_compare.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.json:
        print("成片：%sx%s · %.1fs · 中位运动量 %.4f · 静止段 %.1fs（%.0f%%）" % (
            info["width"], info["height"], info["duration_s"], median_motion, total_still, still_share * 100))
        for x in errors:
            print("  [错误] " + x)
        for x in warnings:
            print("  [提醒] " + x)
        print("报告：%s" % out)
    _cli.report(**report, report=str(out))
    if errors:
        _cli.fail(_cli.ERROR, "成片验收未通过：%s" % "；".join(errors[:4]))


if __name__ == "__main__":
    _cli.run(main)
