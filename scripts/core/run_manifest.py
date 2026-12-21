"""生成 run_manifest.json：记录模板/引擎版本、输入哈希、成片与 QA，方便复盘跨引擎差异。"""
import hashlib
import json
from pathlib import Path

from _util import now_iso, read_json, sha256_file, write_json


def _file_hash(p: Path, n=16):
    return sha256_file(p, n) if p.is_file() else None


def build(wd: Path) -> dict:
    wd = Path(wd)
    meta = read_json(wd / "meta.json", {}) or {}
    state = read_json(wd / "state.json", {}) or {}
    sb = read_json(wd / "design" / "storyboard.json", {}) or {}
    st = read_json(wd / "design" / "style-template.json", {}) or {}
    cover = read_json(wd / "design" / "cover.json", {}) or {}
    qc_dir = wd / "qc"
    qc_reports = {}
    if qc_dir.is_dir():
        for p in sorted(qc_dir.glob("*.json")):
            qc_reports[p.name] = read_json(p, {}) or {}
    outputs = []
    for pat in ("fframes/out/*.mp4", "out/*.mp4", "final/*.mp4", "package/out/*.mp4"):
        for p in sorted(wd.glob(pat)):
            outputs.append({"path": str(p.relative_to(wd)).replace("\\", "/"),
                            "size": p.stat().st_size, "sha256_16": _file_hash(p)})
    assets = []
    for p in sorted((wd / "assets").rglob("*")) if (wd / "assets").is_dir() else []:
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".mov"):
            assets.append({"path": str(p.relative_to(wd)).replace("\\", "/"),
                           "size": p.stat().st_size, "sha256_16": _file_hash(p)})
    return {
        "version": 1,
        "generated_at": now_iso(),
        "workdir": str(wd),
        "title": meta.get("title"),
        "template": {"id": st.get("template_id") or st.get("id") or meta.get("style"),
                     "version": st.get("version"), "hash": _file_hash(wd / "design" / "style-template.json")},
        "engine": {"id": meta.get("engine"), "adapter": (state.get("stages") or {}).get("pack", {}).get("note")},
        "inputs": {
            "copy_sha256_16": _file_hash(wd / "copy.txt"),
            "storyboard_sha256_16": _file_hash(wd / "design" / "storyboard.json"),
            "style_md_sha256_16": _file_hash(wd / "design" / "STYLE.md"),
            "cover_sha256_16": _file_hash(wd / "design" / "cover.json"),
            "brand": meta.get("brand"),
            "duration_target": meta.get("duration_target"),
            "scenes": len(sb.get("scenes") or []),
            "cover": {"present": bool(cover), "visual": ((cover.get("visual_source") or {}).get("path") if cover else None)},
        },
        "outputs": outputs,
        "assets_count": len(assets),
        "assets": assets[:80],
        "qc": qc_reports,
        "stages": {k: {"status": v.get("status"), "updated_at": v.get("updated_at")}
                   for k, v in (state.get("stages") or {}).items()},
    }


def write_manifest(wd: Path) -> dict:
    data = build(wd)
    write_json(Path(wd) / "run_manifest.json", data)
    return data
