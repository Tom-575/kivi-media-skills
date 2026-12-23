"""品牌包初始化、校验与冻结。

  python scripts/brand/check_brand.py --init --brand <目录> --name "<系列名>"
  python scripts/brand/check_brand.py --brand <目录>
  python scripts/brand/check_brand.py --brand <目录> --freeze

支持两种布局：
  结构化：characters/index.json + characters/<id>/... + chibi/index.json + chibi/<id>/*.png
  旧布局：presenter.png + avatar/image.png + voice.json + chibi/*.png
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
from core import brand as brand_assets  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = SKILL_ROOT / "packs" / "brand-template"
REQUIRED = ["brand.json", "theme.json", "style.md"]
LEGACY_REQUIRED = ["presenter.png", "avatar/image.png", "voice.json"]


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
    """品牌包内容哈希：覆盖角色、Q 版变体与公共资产；排除 brand.json 自身与占位文件。"""
    brand_dir = Path(brand_dir)
    files = []
    for p in brand_dir.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(brand_dir)
        if rel.as_posix() == "brand.json" or p.name == ".gitkeep" or "__pycache__" in rel.parts:
            continue
        files.append(p)
    h = hashlib.sha256()
    for p in sorted(files, key=lambda x: x.relative_to(brand_dir).as_posix()):
        h.update(p.relative_to(brand_dir).as_posix().encode("utf-8"))
        h.update(sha256_file(p, 64).encode("ascii"))
    return h.hexdigest()[:16]


def _check_voice(vp, errors, label):
    data = read_json(vp)
    if data is None:
        errors.append("%s 不是合法 JSON" % label)
        return
    ref = data.get("ref") or data.get("reference") or data.get("ref_audio") or ""
    mode = str(data.get("mode") or "").lower()
    backend = str(data.get("backend") or "").lower()
    if (mode == "clone" or "clone" in backend or "qwen3tts" in backend) and not ref:
        errors.append("%s 是克隆/本地音色但缺 ref 音频路径" % label)
    if ref:
        rp = Path(ref)
        if not rp.is_absolute():
            rp = vp.parent / rp
        if not rp.is_file():
            errors.append("%s 的 ref 音频不存在：%s" % (label, ref))
        elif rp.stat().st_size < 1024:
            errors.append("%s 的 ref 音频过小：%s" % (label, ref))


def _check_presenter_size(pp, errors, warnings, label):
    if not pp.is_file():
        return
    try:
        from PIL import Image
        with Image.open(pp) as im:
            w, h = im.size
        if w < 1280 or h < 720:
            warnings.append("%s 尺寸偏小：%dx%d（建议 ≥1280×720）" % (label, w, h))
    except Exception:
        pass


def check_brand(brand_dir):
    brand_dir = Path(brand_dir).expanduser().resolve()
    missing, errors, warnings = [], [], []
    if not brand_dir.is_dir():
        return {"brand_dir": str(brand_dir), "missing": REQUIRED[:], "errors": ["品牌包目录不存在"], "warnings": []}
    for rel in REQUIRED:
        if not (brand_dir / rel).is_file():
            missing.append(rel)

    for rel, keys in (("brand.json", ["id", "name"]), ("theme.json", ["tokens"])):
        p = brand_dir / rel
        if p.is_file():
            data = read_json(p)
            if data is None:
                errors.append("%s 不是合法 JSON" % rel)
            else:
                for k in keys:
                    if not data.get(k):
                        errors.append("%s 缺字段 %s" % (rel, k))

    theme = read_json(brand_dir / "theme.json", {}) or {}
    wm = (theme.get("watermark") or {}).get("logo") or ""
    if wm:
        wp = Path(wm)
        if not wp.is_absolute():
            wp = brand_dir / wp
        if not wp.is_file():
            errors.append("theme.json watermark.logo 不存在：%s" % wm)
    if not theme.get("fonts"):
        errors.append("theme.json 缺 fonts")

    for rel in ("logo_on_light.png", "logo_on_dark.png"):
        if not (brand_dir / rel).is_file():
            errors.append("缺少品牌 Logo：%s" % rel)

    structured = brand_assets.is_structured(brand_dir)
    characters = []
    chibi_count = 0
    if structured:
        idx = read_json(brand_dir / "characters" / "index.json")
        items = (idx or {}).get("items") or {}
        if not isinstance(idx, dict) or not items:
            errors.append("characters/index.json 缺 items")
        else:
            default = idx.get("default")
            if default not in items:
                errors.append("characters/index.json 的 default 不在 items：%s" % default)
            for cid, item in items.items():
                cdir = brand_dir / "characters" / cid
                if not cdir.is_dir():
                    errors.append("characters/%s 目录不存在" % cid)
                    continue
                spp = cdir / "presenter.png"
                sap = cdir / "avatar" / "image.png"
                svp = cdir / "voice.json"
                for rel, pp in (("characters/%s/presenter.png" % cid, spp),
                                ("characters/%s/avatar/image.png" % cid, sap)):
                    if not pp.is_file():
                        missing.append(rel)
                if not svp.is_file():
                    missing.append("characters/%s/voice.json" % cid)
                else:
                    _check_voice(svp, errors, "characters/%s/voice.json" % cid)
                _check_presenter_size(spp, errors, warnings, "characters/%s/presenter.png" % cid)
                characters.append({"id": cid, "name": (item or {}).get("name") or cid,
                                   "default": cid == default})
        cinfo = brand_assets.chibi_info(brand_dir)
        if not (brand_dir / "chibi" / "index.json").is_file():
            errors.append("缺 chibi/index.json（声明 Q 版变体与默认项）")
        else:
            cidx = read_json(brand_dir / "chibi" / "index.json") or {}
            citems = cidx.get("items") or {}
            if not citems:
                errors.append("chibi/index.json 缺 items")
            elif cidx.get("default") not in citems:
                errors.append("chibi/index.json 的 default 不在 items：%s" % cidx.get("default"))
            for vid in citems:
                if not (brand_dir / "chibi" / vid).is_dir():
                    errors.append("chibi/%s 目录不存在" % vid)
        chibi_count = sum(len(v["files"]) for v in cinfo["items"].values())
        if chibi_count == 0:
            warnings.append("chibi/ 里还没有 Q 版贴纸 PNG")
    else:
        for rel in LEGACY_REQUIRED:
            if not (brand_dir / rel).is_file():
                missing.append(rel)
        vp = brand_dir / "voice.json"
        if vp.is_file():
            _check_voice(vp, errors, "voice.json")
        _check_presenter_size(brand_dir / "presenter.png", errors, warnings, "presenter.png")
        chibi = brand_dir / "chibi"
        chibi_count = len(list(chibi.glob("*.png"))) if chibi.is_dir() else 0
        if chibi_count == 0:
            warnings.append("chibi/ 里还没有 Q 版贴纸 PNG")
        for rel, msg in (("bgm.wav", "没有固定 BGM"), ("avatar_prompt.txt", "没有数字人动作提示词")):
            if not (brand_dir / rel).is_file():
                warnings.append(msg)

    if structured:
        if not (brand_dir / "bgm.wav").is_file():
            warnings.append("没有固定 BGM")
    data = read_json(brand_dir / "brand.json", {}) or {}
    h = compute_hash(brand_dir)
    frozen = bool(data.get("hash")) and data.get("hash") == h
    if data.get("hash") and not frozen:
        warnings.append("品牌包内容与 brand.json.hash 不一致，需重新 --freeze")
    return {"brand_dir": str(brand_dir), "missing": missing, "errors": errors, "warnings": warnings,
            "hash": h, "frozen": frozen, "chibi": chibi_count, "characters": characters,
            "structured": structured}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand", default="")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--audit", action="store_true", help="盘点工作区全部品牌包的资产缺口")
    ap.add_argument("--name", default="")
    ap.add_argument("--id", default="")
    a = ap.parse_args()

    if not a.audit and not a.brand:
        ap.error("the following arguments are required: --brand")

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
