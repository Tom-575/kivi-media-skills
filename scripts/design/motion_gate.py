"""成片运动门禁：抽 2fps 灰度帧做帧差，统计每秒是否有画面变化，阻断“静态成片”。

  python scripts/design/motion_gate.py --video final.mp4 [--min-ratio 0.5] [--max-static 3.0]
"""
import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        import shutil
        exe = shutil.which("ffmpeg")
        if not exe:
            _cli.fail(_cli.DEPS, "找不到 ffmpeg：安装 imageio-ffmpeg 或把 ffmpeg 加入 PATH")
        return exe


def analyze_video(path, fps=2, threshold=0.35):
    ff = _ffmpeg()
    w, h = 160, 90
    cmd = [ff, "-v", "error", "-i", str(path), "-vf",
           "fps=%d,scale=%d:%d,format=gray" % (fps, w, h), "-f", "rawvideo", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or not r.stdout:
        _cli.fail(_cli.ERROR, "运动检测抽帧失败：%s" % (r.stderr.decode("utf-8", "replace")[:200]))
    size = w * h
    frames = [r.stdout[i:i + size] for i in range(0, len(r.stdout) - size + 1, size)]
    if len(frames) < 2:
        return {"frames": len(frames), "duration": 0.0, "moving_ratio": 0.0, "max_static_streak": 0.0,
                "moving_seconds": 0, "static_seconds": 0, "threshold": threshold, "diffs": []}
    diffs = []
    for i in range(1, len(frames)):
        a, b = frames[i - 1], frames[i]
        s = sum(abs(x - y) for x, y in zip(a, b))
        diffs.append(s / size)
    duration = len(frames) / fps
    total_secs = max(1, int(duration))
    per_sec = []
    for s in range(total_secs):
        vals = [diffs[i - 1] for i in range(1, len(frames))
                if s <= (i / fps) < s + 1]
        per_sec.append(max(vals) if vals else 0.0)
    def flat_ratio(frame):
        buckets = {}
        for v in frame:
            b = v >> 4
            buckets[b] = buckets.get(b, 0) + 1
        return max(buckets.values()) / len(frame) if buckets else 0.0
    flat_ratios = [flat_ratio(f) for f in frames]
    flat_max = max(flat_ratios) if flat_ratios else 0.0
    moving = [v >= threshold for v in per_sec]
    streak = best = 0
    for m in moving:
        if m:
            streak = 0
        else:
            streak += 1
            best = max(best, streak)
    return {
        "frames": len(frames),
        "duration": round(duration, 2),
        "moving_ratio": round(sum(1 for x in moving if x) / len(moving), 3),
        "max_static_streak": float(best),
        "moving_seconds": sum(1 for x in moving if x),
        "static_seconds": sum(1 for x in moving if not x),
        "threshold": threshold,
        "per_second": [round(v, 3) for v in per_sec],
        "max_flat_ratio": round(flat_max, 3),
        "visual_warnings": (["检测到疑似大面积纯色/半透明卡块或持续遮罩：最大平坦色块占比 %.0f%%" % (flat_max * 100)]
                            if flat_max >= 0.55 else []),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--min-ratio", type=float, default=0.5)
    ap.add_argument("--max-static", type=float, default=3.0)
    ap.add_argument("--threshold", type=float, default=0.35)
    ap.add_argument("--max-flat-ratio", type=float, default=0.72)
    a = ap.parse_args()
    p = Path(a.video)
    if not p.is_file():
        _cli.fail(_cli.ERROR, "找不到成片：%s" % p)
    res = analyze_video(p, threshold=a.threshold)
    ok = (res["moving_ratio"] >= a.min_ratio and res["max_static_streak"] <= a.max_static
          and res.get("max_flat_ratio", 0) <= a.max_flat_ratio)
    res.update({"video": str(p), "min_ratio": a.min_ratio, "max_static": a.max_static,
                "max_flat_ratio_limit": a.max_flat_ratio, "passed": ok,
                "next": "运动量与视觉规则达标，可交付" if ok else ("检测到大面积卡块/遮罩或运动不足：检查平铺色块/遮罩，给场景补入场/强调/贴纸动画，禁止静帧超过 %.1fs" % a.max_static)})
    _cli.report(**res)
    print("运动门禁：%s（moving %.0f%%，最长静帧 %.1fs，最大平坦块 %.0f%%，阈值 %.0f%% / %.1fs / %.0f%%）" % (
        "通过" if ok else "未通过", res["moving_ratio"] * 100, res["max_static_streak"],
        res.get("max_flat_ratio", 0) * 100, a.min_ratio * 100, a.max_static, a.max_flat_ratio * 100))
    if not ok:
        _cli.fail(_cli.ERROR, "运动/视觉门禁未通过：moving %.0f%%（阈值 %.0f%%）、最长静帧 %.1fs（阈值 %.1fs）、最大平坦块 %.0f%%（阈值 %.0f%%）" % (
            res["moving_ratio"] * 100, a.min_ratio * 100, res["max_static_streak"], a.max_static,
            res.get("max_flat_ratio", 0) * 100, a.max_flat_ratio * 100))


if __name__ == "__main__":
    _cli.run(main)
