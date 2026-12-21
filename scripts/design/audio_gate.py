"""音频门禁：时长、响度、削波、静音段检查。

  python scripts/design/audio_gate.py --video final.mp4 [--target-seconds 30]
  python scripts/design/audio_gate.py --audio out/merged.wav --target-seconds 30
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import media_seconds  # noqa: E402


def _ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if not exe:
            _cli.fail(_cli.DEPS, "找不到 ffmpeg：安装 imageio-ffmpeg 或把 ffmpeg 加入 PATH")
        return exe


def analyze(path, target_seconds=0.0):
    ff = _ffmpeg()
    p = Path(path)
    if not p.is_file():
        _cli.fail(_cli.ERROR, "找不到媒体文件：%s" % p)
    r = subprocess.run([ff, "-hide_banner", "-i", str(p), "-vn", "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    text = (r.stderr or "") + (r.stdout or "")
    mean_m = re.search(r"mean_volume:\s*(-?[\d.]+)\s*dB", text)
    max_m = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", text)
    mean_db = float(mean_m.group(1)) if mean_m else None
    max_db = float(max_m.group(1)) if max_m else None
    sr = subprocess.run([ff, "-hide_banner", "-i", str(p), "-vn", "-af", "silencedetect=noise=-45dB:d=2", "-f", "null", "-"],
                        capture_output=True, text=True, encoding="utf-8", errors="replace")
    silences = [float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", (sr.stderr or "") + (sr.stdout or ""))]
    duration = media_seconds(str(p))
    errors, warnings = [], []
    if not mean_m:
        errors.append("音频检测失败：没有解析到 mean_volume（可能没有音轨）")
    if mean_db is not None and mean_db < -32:
        errors.append("整体音量过低：mean %.1f dB（建议 ≥ -32 dB）" % mean_db)
    if mean_db is not None and mean_db > -10:
        warnings.append("整体音量偏高：mean %.1f dB（建议 -20 ~ -12 dB）" % mean_db)
    if max_db is not None and max_db >= -0.1:
        errors.append("音频削波风险：max %.1f dB" % max_db)
    if any(s >= 3.0 for s in silences):
        warnings.append("存在 ≥3 秒静音段：%s" % ", ".join("%.1fs" % s for s in silences if s >= 3.0))
    if target_seconds:
        lo, hi = target_seconds * 0.92, target_seconds * 1.08
        if duration > hi:
            errors.append("成片时长 %.1fs 超过目标 %.1fs（+8%% 上限 %.1fs）" % (duration, target_seconds, hi))
        elif duration < lo:
            warnings.append("成片时长 %.1fs 低于目标 %.1fs（-8%% 下限 %.1fs）" % (duration, target_seconds, lo))
    return {
        "path": str(p), "duration": duration, "target_seconds": target_seconds or None,
        "mean_db": mean_db, "max_db": max_db, "silences_over_2s": silences,
        "errors": errors, "warnings": warnings,
        "listen_required": ["开头 3 秒音色/口播", "转折段 BGM 压低", "片尾收束与音效触发"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video")
    ap.add_argument("--audio")
    ap.add_argument("--target-seconds", type=float, default=0)
    a = ap.parse_args()
    path = a.video or a.audio
    if not path:
        _cli.fail(_cli.USAGE, "需要 --video 或 --audio")
    res = analyze(path, a.target_seconds)
    res["passed"] = not res["errors"]
    res["next"] = "音频门禁通过；仍需人工试听以下节点：%s" % "、".join(res["listen_required"]) if res["passed"] else "修复音频问题后重跑"
    _cli.report(**res)
    print("音频门禁：%s（时长 %.1fs，mean %s dB，max %s dB，静音段 %d）" % (
        "通过" if res["passed"] else "未通过", res["duration"], res["mean_db"], res["max_db"], len(res["silences_over_2s"])))
    for e in res["errors"]:
        print("  [错误] " + e)
    for w in res["warnings"]:
        print("  [提醒] " + w)
    if res["errors"]:
        _cli.fail(_cli.ERROR, "音频门禁未通过：%s" % "；".join(res["errors"][:5]))


if __name__ == "__main__":
    _cli.run(main)
