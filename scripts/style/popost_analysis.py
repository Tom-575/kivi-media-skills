"""popost 参考片拆解后端：调用本机 popost CLI 的本地测量（0 credits）。

  popost video describe <video> --out <dir> --no-speech --no-sound-analysis

产出 REFERENCE.md / timeline.md / shots/NN.md / opening.jpg / shots/NN-frames.jpg /
transitions/NN.jpg / measure.json / tracks.json / unrecovered.json，供模板撰写与实测字段映射。
popost 未安装时返回 {"ok": False, ...}，调用方回退到自带 ffmpeg 分析。
"""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _util import read_json  # noqa: E402


def available():
    return bool(shutil.which("popost"))


def _last_json(text):
    for line in reversed((text or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return {}


def summarize_measure(measure):
    """把 measure.json 压成模板/报告需要的摘要。"""
    if not isinstance(measure, dict) or not measure:
        return {}
    src = measure.get("source") or {}
    fps = float(src.get("fps") or 30) or 30.0
    shots = measure.get("shots") or []
    boundaries = measure.get("boundaries") or []
    shot_durs = [round((s.get("end", 0) - s.get("start", 0)) / fps, 2) for s in shots]
    event_count = sum(len(s.get("events") or []) for s in shots)
    cam_kinds = {}
    for s in shots:
        k = (s.get("camera") or {}).get("kind") or "unknown"
        cam_kinds[k] = cam_kinds.get(k, 0) + 1
    b_kinds = {}
    for b in boundaries:
        k = b.get("kind") or "cut"
        b_kinds[k] = b_kinds.get(k, 0) + 1
    palette = []
    for s in shots:
        for p in s.get("palette") or []:
            if isinstance(p, dict) and p.get("hex"):
                palette.append([p["hex"], round(float(p.get("share") or 0), 3)])
    palette.sort(key=lambda x: x[1], reverse=True)
    motion = measure.get("motion") or {}
    amounts = [float(x) for x in (motion.get("amount") or []) if isinstance(x, (int, float))]
    return {
        "fps": fps,
        "frames": src.get("frames"),
        "duration_s": src.get("duration"),
        "shots": len(shots),
        "shot_durations_s": shot_durs,
        "median_shot_s": sorted(shot_durs)[len(shot_durs) // 2] if shot_durs else None,
        "p90_shot_s": sorted(shot_durs)[int(len(shot_durs) * 0.9)] if shot_durs else None,
        "cuts_per_min": round(max(len(shots) - 1, 0) / max(float(src.get("duration") or 1), 0.1) * 60, 1),
        "boundaries": len(boundaries),
        "boundary_kinds": b_kinds,
        "events": event_count,
        "camera_kinds": cam_kinds,
        "palette": palette[:8],
        "background": (shots[0].get("background") if shots else "") or "",
        "motion_mean": round(sum(amounts) / len(amounts), 4) if amounts else None,
        "motion_max": round(max(amounts), 4) if amounts else None,
    }


def describe(video, out_dir, timeout=900, no_speech=True, no_sound=True):
    """运行 popost describe（本地测量，默认不带语音/听辨，不产生费用）。"""
    exe = shutil.which("popost")
    if not exe:
        return {"ok": False, "available": False, "error": "未安装 popost CLI，跳过 popost 拆解（回退 ffmpeg 分析）"}
    out_dir = Path(out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [exe, "video", "describe", str(video), "--out", str(out_dir)]
    if no_speech:
        cmd.append("--no-speech")
    if no_sound:
        cmd.append("--no-sound-analysis")
    started = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "available": True, "dir": str(out_dir), "error": "popost describe 超时（%ds）" % timeout}
    res = _last_json(r.stdout)
    if r.returncode != 0 or not res.get("ok"):
        return {"ok": False, "available": True, "dir": str(out_dir), "exit": r.returncode,
                "error": ((r.stderr or r.stdout or "").strip()[-300:]) or "popost describe 失败"}
    measure = read_json(out_dir / "measure.json", {}) or {}
    unrec = read_json(out_dir / "unrecovered.json", {}) or {}
    unrecovered = unrec.get("unrecovered") or []
    info = {
        "ok": True,
        "available": True,
        "dir": str(out_dir),
        "seconds": round(time.time() - started, 1),
        "charged_credits": res.get("chargedCredits", 0),
        "files": res.get("files") or [],
        "pictures": res.get("pictures") or {},
        "left_out": res.get("leftOut") or [],
        "unrecovered": unrecovered,
        "measure_path": str(out_dir / "measure.json"),
        "summary": summarize_measure(measure),
        "command": " ".join(cmd),
    }
    return info
