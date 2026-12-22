"""模板回放校验：证明模板能落到工程、引擎能执行、且不含硬编码。

  python scripts/style/replay_check.py <template-id> [--json]

检查：严格 schema 校验 → engine_hint 已注册且可用 → beat_sheet 原语在引擎能力表非 unsupported →
scene_template 骨架存在且无 hex/品牌字面量 → 用夹具品牌包 apply 到临时工程并核对 style-template.json / STYLE.md。
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import read_json  # noqa: E402
from core import registry  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")
PNG = b"\x89PNG\r\n\x1a\n"


def _make_fixture(root):
    """临时工程 + 最小品牌包（不依赖真实品牌，验证变量注入通路）。"""
    wd = root / "wd"
    (wd / "design").mkdir(parents=True)
    (wd / "copy.txt").write_text("大家好，今天讲一个流程。\n我们下次见！", encoding="utf-8")
    (wd / "script.json").write_text(json.dumps({"title": "回放测试", "sentences": ["大家好，今天讲一个流程。"]},
                                               ensure_ascii=False), encoding="utf-8")
    (wd / "meta.json").write_text(json.dumps({"title": "回放测试", "aspect": "16:9", "fps": 30},
                                             ensure_ascii=False), encoding="utf-8")
    brand = root / "brand"
    (brand / "chibi").mkdir(parents=True)
    (brand / "avatar").mkdir(parents=True)
    (brand / "brand.json").write_text(json.dumps({"id": "fixture", "name": "夹具品牌", "channel": "夹具频道"},
                                                 ensure_ascii=False), encoding="utf-8")
    (brand / "theme.json").write_text(json.dumps({
        "tokens": {"bg": "#101010", "ink": "#f5f5f5", "accent": "#22c55e", "accent2": "#eab308"},
        "fonts": {"title": "sans-serif", "body": "sans-serif"},
        "layout": {"safeBottom": "12%"},
        "watermark": {"opacity": 0.6},
    }, ensure_ascii=False), encoding="utf-8")
    (brand / "voice.json").write_text(json.dumps({"ref": "ref.wav"}), encoding="utf-8")
    for rel in ("logo_on_light.png", "logo_on_dark.png", "presenter.png", "chibi/01.png", "avatar/image.png"):
        (brand / rel).write_bytes(PNG)
    (brand / "ref.wav").write_bytes(b"\x00" * 2048)
    return wd, brand


def replay(template_id):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import style  # noqa: E402

    errs, warnings = [], []
    t = style.find_template(template_id)
    if not t:
        return {"ok": False, "errors": ["找不到模板：%s" % template_id], "warnings": []}
    errs.extend("validate: " + e for e in style.validate_template(t, strict=True))
    engine_id = (t.get("engine_hint") or "").strip()
    entry = registry.get_engine(engine_id) if engine_id else None
    if not engine_id:
        errs.append("engine_hint 为空")
    elif not entry:
        errs.append("engine_hint 未注册：%s" % engine_id)
    else:
        info = registry.check_engine(entry)
        if not info.get("ok"):
            errs.append("引擎 %s 不可用：缺 %s" % (engine_id, info.get("missing_bins")))
        caps_path = SKILL_ROOT / "engines" / engine_id / "capabilities.json"
        if caps_path.is_file():
            pmap = (read_json(caps_path, {}) or {}).get("primitives") or {}
            for i, b in enumerate(t.get("beat_sheet") or []):
                prim = (b or {}).get("primitive") if isinstance(b, dict) else None
                if prim and (pmap.get(prim) or {}).get("support") == "unsupported":
                    errs.append("beat_sheet[%d].primitive %s 不被引擎 %s 支持" % (i, prim, engine_id))
        else:
            warnings.append("引擎 %s 缺 capabilities.json，原语支持未校验" % engine_id)
    stpl = t.get("scene_template")
    if stpl:
        p = Path(stpl) if Path(stpl).is_absolute() else SKILL_ROOT / stpl
        if not p.exists():
            errs.append("scene_template 不存在：%s" % stpl)
        else:
            files = [p] if p.is_file() else sorted(x for x in p.rglob("*") if x.suffix.lower() in (".html", ".css", ".js"))
            if not files:
                errs.append("scene_template 目录下没有可复用骨架文件：%s" % stpl)
            for fp in files:
                txt = fp.read_text(encoding="utf-8", errors="replace")
                if HEX_RE.search(txt):
                    errs.append("scene_template 含硬编码 hex 颜色：%s（%s）" % (HEX_RE.search(txt).group(0), fp.name))
                for name in style._brand_literals():
                    if name and name in txt:
                        errs.append("scene_template 含硬编码品牌字面量：%s（%s）" % (name, fp.name))
    applied_ok = False
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        wd, brand = _make_fixture(root)
        r = subprocess.run([sys.executable, str(SKILL_ROOT / "scripts" / "style" / "style.py"), "apply",
                            t["id"], "--workdir", str(wd), "--brand", str(brand), "--json"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        st_path = wd / "design" / "style-template.json"
        if r.returncode != 0 or not st_path.is_file():
            errs.append("apply 失败：%s" % ((r.stderr or r.stdout or "").strip()[-200:]))
        else:
            st = read_json(st_path, {}) or {}
            if st.get("template_id") != t["id"]:
                errs.append("apply 产物 template_id 不一致")
            if not (st.get("brand") or {}).get("variables"):
                errs.append("apply 产物缺 brand.variables")
            for key in ("narrative_animation", "effects", "beat_sheet", "shot_types", "asset_manifest"):
                if t.get(key) and not st.get(key):
                    errs.append("apply 产物缺模板字段：%s" % key)
            applied_ok = not errs
    return {"ok": not errs, "template": t["id"], "version": t["_version"], "engine": engine_id,
            "applied": applied_ok, "errors": errs, "warnings": warnings}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("template")
    a = ap.parse_args()
    res = replay(a.template)
    _cli.report(**res)
    if not res["ok"]:
        print("模板回放校验失败：%s" % "；".join(res["errors"]), file=sys.stderr)
        _cli.fail(_cli.ERROR, "模板回放校验未通过：%s" % a.template)
    print("模板回放校验通过：%s@%s（引擎 %s）" % (res["template"], res["version"], res["engine"]))


if __name__ == "__main__":
    _cli.run(main)
