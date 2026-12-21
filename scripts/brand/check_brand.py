"""品牌包初始化、校验与冻结。

  python scripts/brand/check_brand.py --init --brand <目录> --name "<系列名>"
  python scripts/brand/check_brand.py --brand <目录>
  python scripts/brand/check_brand.py --brand <目录> --freeze
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import now_iso, read_json, sha256_file, write_json  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = SKILL_ROOT / "packs" / "brand-template"
REQUIRED = ["brand.json", "presenter.png", "avatar/image.png", "theme.json", "voice.json", "style.md"]


def init_brand(brand_dir, name="", brand_id=""):
    brand_dir = Path(brand_dir).expanduser().resolve()
    brand_dir.mkdir(parents=True, exist_ok=True)
    if TEMPLATE.is_dir():
        for src in TEMPLATE.rglob("*"):
            if src.is_dir():
                continue
            rel = src.relative_to(TEMPLATE)
            dst = brand_dir / rel
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
    for d in ("avatar", "chibi", "sfx"):
        (brand_dir / d).mkdir(parents=True, exist_ok=True)
    bj = brand_dir / "brand.json"
    data = read_json(bj, {}) or {}
    if not data.get("id"):
        data["id"] = brand_id or brand_dir.name
    if name and not data.get("name"):
        data["name"] = name
    data.setdefault("version", 1)
    data.setdefault("created_at", now_iso())
    write_json(bj, data)
    return brand_dir


def compute_hash(brand_dir):
    brand_dir = Path(brand_dir)
    files = []
    for rel in ("presenter.png", "avatar/image.png", "theme.json", "voice.json", "style.md", "avatar_prompt.txt", "bgm.wav"):
        p = brand_dir / rel
        if p.is_file():
            files.append(p)
    chibi = brand_dir / "chibi"
    if chibi.is_dir():
        files += sorted(p for p in chibi.glob("*.png") if p.is_file())
    h = hashlib.sha256()
    for p in sorted(files, key=lambda x: str(x.relative_to(brand_dir))):
        h.update(str(p.relative_to(brand_dir)).replace("\\", "/").encode("utf-8"))
        h.update(sha256_file(p, 64).encode("ascii"))
    return h.hexdigest()[:16]


def check_brand(brand_dir):
    brand_dir = Path(brand_dir).expanduser().resolve()
    missing, errors, warnings = [], [], []
    if not brand_dir.is_dir():
        return {"brand_dir": str(brand_dir), "missing": REQUIRED[:], "errors": ["品牌包目录不存在"], "warnings": []}
    for rel in REQUIRED:
        if not (brand_dir / rel).is_file():
            missing.append(rel)
    for rel, keys in (("brand.json", ["id", "name"]), ("theme.json", ["tokens"]), ("voice.json", [])):
        p = brand_dir / rel
        if p.is_file():
            data = read_json(p)
            if data is None:
                errors.append("%s 不是合法 JSON" % rel)
                continue
            for k in keys:
                if not data.get(k):
                    errors.append("%s 缺字段 %s" % (rel, k))
            if rel == "voice.json":
                ref = data.get("ref") or data.get("reference") or data.get("ref_audio") or ""
                mode = str(data.get("mode") or "").lower()
                backend = str(data.get("backend") or "").lower()
                if (mode == "clone" or "clone" in backend or "qwen3tts" in backend) and not ref:
                    errors.append("voice.json 是克隆/本地音色但缺 ref 音频路径")
                if ref:
                    rp = Path(ref)
                    if not rp.is_absolute():
                        rp = brand_dir / rp
                    if not rp.is_file():
                        errors.append("voice.json 的 ref 音频不存在：%s" % ref)
                    elif rp.stat().st_size < 1024:
                        errors.append("voice.json 的 ref 音频过小：%s" % ref)
            if rel == "theme.json":
                wm = (data.get("watermark") or {}).get("logo") or ""
                if wm:
                    wp = Path(wm)
                    if not wp.is_absolute():
                        wp = brand_dir / wp
                    if not wp.is_file():
                        errors.append("theme.json watermark.logo 不存在：%s" % wm)
    for rel in ("logo_on_light.png", "logo_on_dark.png"):
        if not (brand_dir / rel).is_file():
            errors.append("缺少品牌 Logo：%s" % rel)
    chibi = brand_dir / "chibi"
    n_chibi = len(list(chibi.glob("*.png"))) if chibi.is_dir() else 0
    if n_chibi == 0:
        warnings.append("chibi/ 里还没有 Q 版贴纸 PNG")
    for rel, msg in (("bgm.wav", "没有固定 BGM"), ("avatar_prompt.txt", "没有数字人动作提示词")):
        if not (brand_dir / rel).is_file():
            warnings.append(msg)
    fonts = ((read_json(brand_dir / "theme.json", {}) or {}).get("fonts") or {})
    if not fonts:
        errors.append("theme.json 缺 fonts")
    if (brand_dir / "presenter.png").is_file():
        try:
            from PIL import Image
            with Image.open(brand_dir / "presenter.png") as im:
                w, h = im.size
            if w < 1280 or h < 720:
                warnings.append("presenter.png 尺寸偏小：%dx%d（建议 ≥1280×720）" % (w, h))
        except Exception:
            pass
    data = read_json(brand_dir / "brand.json", {}) or {}
    h = compute_hash(brand_dir)
    frozen = bool(data.get("hash")) and data.get("hash") == h
    if data.get("hash") and not frozen:
        warnings.append("品牌包内容与 brand.json.hash 不一致，需重新 --freeze")
    return {"brand_dir": str(brand_dir), "missing": missing, "errors": errors, "warnings": warnings,
            "hash": h, "frozen": frozen, "chibi": n_chibi}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", required=True)
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--audit", action="store_true", help="盘点工作区全部品牌包的资产缺口")
    ap.add_argument("--name", default="")
    ap.add_argument("--id", default="")
    a = ap.parse_args()

    if a.audit:
        brands_root = Path.home() / ".kivi-media" / "brands"
        import os
        override = os.environ.get("KIVI_WORKSPACE", "").strip()
        if override:
            brands_root = Path(override) / "brands"
        rows = []
        if brands_root.is_dir():
            for d in sorted(p for p in brands_root.iterdir() if p.is_dir()):
                info = check_brand(d)
                rows.append({"brand": d.name, "missing": info["missing"],
                             "errors": info["errors"], "warnings": info["warnings"],
                             "frozen": info["frozen"]})
        _cli.report(audit=rows, brands=len(rows),
                    next="缺资产的包按 --init 模板补齐；单包详情用 --brand <目录>")
        print(json.dumps(rows, ensure_ascii=False, indent=1) if rows else "（工作区还没有品牌包）")
        return

    if a.init:
        bd = init_brand(a.brand, a.name, a.id)
        _cli.report(brand_dir=str(bd), initialized=True,
                    next="补齐 presenter.png、avatar/image.png、theme.json、voice.json、style.md，然后运行 check_brand.py --brand <目录> --freeze")
        print("品牌包已初始化：%s" % bd)
        return

    info = check_brand(a.brand)
    if a.freeze:
        if info["missing"] or info["errors"]:
            _cli.report(**info, next="先补齐 missing/errors 再 --freeze")
            _cli.fail(_cli.ERROR, "品牌包不完整，不能冻结：缺 %s；错误 %s" % (info["missing"], info["errors"]))
        bj = Path(info["brand_dir"]) / "brand.json"
        data = read_json(bj, {}) or {}
        data["hash"] = info["hash"]
        data["frozen_at"] = now_iso()
        write_json(bj, data)
        info["frozen"] = True
        info["next"] = "在项目 meta.json 的 brand 填品牌包名字或路径，继续 voice 阶段"
        _cli.report(**info)
        print("品牌包已冻结：%s（hash %s）" % (info["brand_dir"], info["hash"]))
        return

    info["next"] = "补齐 missing 后运行 --freeze" if info["missing"] else "运行 --freeze 冻结品牌包"
    _cli.report(**info)
    print("品牌包 %s：缺 %d 项，错误 %d，提醒 %d，hash %s" % (
        info["brand_dir"], len(info["missing"]), len(info["errors"]), len(info["warnings"]), info["hash"]))
    for x in info["missing"]:
        print("  [缺] " + x)
    for x in info["errors"]:
        print("  [错误] " + x)
    for x in info["warnings"]:
        print("  [提醒] " + x)
    if info["missing"] or info["errors"]:
        _cli.fail(_cli.ERROR, "品牌包校验未通过：缺 %s；错误 %s" % (info["missing"], info["errors"]))


if __name__ == "__main__":
    _cli.run(main)
