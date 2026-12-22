"""保真门禁：把成片与参考片做本地测量对比（popost measure，0 credits；不可用回退时长/规格）。

  python scripts/design/fidelity_gate.py --workdir <wd> --video <final.mp4> [--reference <ref.mp4>] [--min-score 0.55]

参考片查找顺序：--reference → meta.reference_video → <wd>/reference*.mp4 → <wd>/reference/*.mp4 → <wd>/design/reference*.mp4。
没有参考片时返回 skipped（不阻断）；有参考片且综合分低于阈值时退出码 1，并写入 qc/fidelity_report.json。
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import media_seconds, read_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
VIDEO_EXT = (".mp4", ".mov", ".webm", ".mkv")


def find_reference(wd, explicit=""):
    if explicit:
        p = Path(explicit).expanduser()
        return p if p.is_file() else None
    meta = read_json(wd / "meta.json", {}) or {}
    cands = []
    if meta.get("reference_video"):
        cands.append(Path(meta["reference_video"]))
    for pat in ("reference*.mp4", "reference/*.mp4", "design/reference*.mp4"):
        cands.extend(sorted(wd.glob(pat)))
    for p in cands:
        if p.is_file():
            return p
    return None


def _measure(video):
    """优先 popost measure；不可用回退为时长+规格。"""
    exe = shutil.which("popost")
    if exe:
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "measure.json"
            r = subprocess.run([exe, "video", "measure", str(video), "--out", str(out)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            if r.returncode == 0 and out.is_file():
                sys.path.insert(0, str(SKILL_ROOT / "scripts" / "style"))
                import popost_analysis  # noqa: E402
                m = read_json(out, {}) or {}
                s = popost_analysis.summarize_measure(m)
                return {"backend": "popost", "summary": s, "shots": m.get("shots") or []}
    return {"backend": "fallback", "summary": {"duration_s": media_seconds(str(video))}, "shots": []}


def _close(a, b):
    a = float(a or 0)
    b = float(b or 0)
    if a <= 0 and b <= 0:
        return 1.0
    return max(0.0, 1.0 - abs(a - b) / max(a, b, 1e-6))


def _palette_overlap(pa, pb):
    """两组 hex 色板按最近色距离加权覆盖：0~1。"""
    if not pa or not pb:
        return None

    def rgb(h):
        h = str(h).lstrip("#")
        if len(h) != 6:
            return None
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))

    def dist(x, y):
        return sum((u - v) ** 2 for u, v in zip(x, y)) ** 0.5

    total, hit = 0.0, 0.0
    for hx, share in pa:
        c = rgb(hx)
        if not c:
            continue
        best = min((dist(c, rgb(hy)) for hy, _ in pb if rgb(hy)), default=999)
        total += share
        hit += share * max(0.0, 1.0 - best / 180.0)
    return (hit / total) if total else None


def evaluate(ref_video, final_video):
    r, f = _measure(ref_video), _measure(final_video)
    rs, fs = r["summary"], f["summary"]
    dims = {}
    if r["backend"] == "popost" and f["backend"] == "popost":
        dims["duration"] = {"ref": rs.get("duration_s"), "final": fs.get("duration_s"),
                            "score": _close(rs.get("duration_s"), fs.get("duration_s"))}
        dims["cuts_per_min"] = {"ref": rs.get("cuts_per_min"), "final": fs.get("cuts_per_min"),
                                "score": _close(rs.get("cuts_per_min"), fs.get("cuts_per_min"))}
        dims["median_shot_s"] = {"ref": rs.get("median_shot_s"), "final": fs.get("median_shot_s"),
                                 "score": _close(rs.get("median_shot_s"), fs.get("median_shot_s"))}
        dims["motion_mean"] = {"ref": rs.get("motion_mean"), "final": fs.get("motion_mean"),
                               "score": _close(rs.get("motion_mean"), fs.get("motion_mean"))}
        po = _palette_overlap(rs.get("palette"), fs.get("palette"))
        if po is not None:
            dims["palette"] = {"ref": rs.get("palette")[:4], "final": fs.get("palette")[:4], "score": round(po, 3)}
        weights = {"duration": 0.2, "cuts_per_min": 0.25, "median_shot_s": 0.15,
                   "motion_mean": 0.2, "palette": 0.2}
    else:
        dims["duration"] = {"ref": media_seconds(str(ref_video)), "final": media_seconds(str(final_video)),
                            "score": _close(media_seconds(str(ref_video)), media_seconds(str(final_video)))}
        weights = {"duration": 1.0}
    wsum = sum(weights.get(k, 0) for k in dims)
    score = sum(v["score"] * weights.get(k, 0) for k, v in dims.items()) / wsum if wsum else 0.0
    return {"backend": r["backend"] if r["backend"] == f["backend"] else "mixed",
            "reference": str(ref_video), "final": str(final_video),
            "score": round(score, 3), "dimensions": dims,
            "ref_summary": rs, "final_summary": fs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--reference", default="")
    ap.add_argument("--min-score", type=float, default=0.55)
    a = ap.parse_args()
    wd = Path(a.workdir).expanduser().resolve()
    final = Path(a.video).expanduser().resolve()
    if not final.is_file():
        _cli.fail(_cli.USAGE, "成片不存在：%s" % final)
    ref = find_reference(wd, a.reference)
    if not ref:
        _cli.report(skipped=True, reason="项目未提供参考片（meta.reference_video 或 wd/reference.mp4）",
                    next="交付；如需保真门禁，把参考片放到 wd/reference.mp4 后重跑 qc")
        print("保真门禁跳过：无参考片")
        return
    rep = evaluate(ref, final)
    rep["min_score"] = a.min_score
    rep["passed"] = rep["score"] >= a.min_score
    (wd / "qc").mkdir(exist_ok=True)
    (wd / "qc" / "fidelity_report.json").write_text(
        __import__("json").dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    dim_txt = "；".join("%s %s→%s(%.2f)" % (k, v.get("ref"), v.get("final"), v["score"]) for k, v in rep["dimensions"].items())
    if not rep["passed"]:
        _cli.report(fidelity=rep, next="按 fidelity_report 差距项调整分镜节奏/素材运动/配色（%s），重渲后重跑 qc" % dim_txt)
        _cli.fail(_cli.ERROR, "保真门禁未通过：得分 %.2f < %.2f（%s）" % (rep["score"], a.min_score, dim_txt))
    _cli.report(fidelity=rep, next="查看 run_manifest.json 后交付")
    print("保真门禁通过：%.2f（%s）" % (rep["score"], dim_txt))


if __name__ == "__main__":
    _cli.run(main)
