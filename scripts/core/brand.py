"""品牌包资产解析：统一新旧布局，给出角色（男KIVI/女KIVI）与 Q 版变体的默认项。

结构化布局：
  brand/characters/index.json   {"default": "female", "items": {"female": {"name": "女KIVI"}, ...}}
  brand/characters/<id>/{presenter.png, avatar/image.png, voice.json, avatar_prompt.txt}
  brand/chibi/index.json        {"default": "kiviq", "items": {"kiviq": {"name": "KIVIQ版"}}}
  brand/chibi/<id>/*.png

旧布局（兼容）：brand/presenter.png、brand/avatar/image.png、brand/voice.json、brand/chibi/*.png。

选择优先级：显式传入 > 项目 meta.json 的 character/chibi > index.json 的 default。
"""
import json
from pathlib import Path


def _read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def is_structured(brand_dir):
    return (Path(brand_dir) / "characters" / "index.json").is_file()


def characters_info(brand_dir):
    """返回 {"default": id, "items": {id: {"name": ...}}}；旧布局收敛为单个 default。"""
    brand_dir = Path(brand_dir)
    if is_structured(brand_dir):
        idx = _read_json(brand_dir / "characters" / "index.json")
        items = {k: v for k, v in (idx.get("items") or {}).items()
                 if isinstance(v, dict) and (brand_dir / "characters" / k).is_dir()}
        default = idx.get("default") if idx.get("default") in items else (next(iter(items), ""))
        return {"default": default, "items": items}
    bj = _read_json(brand_dir / "brand.json")
    return {"default": "default", "items": {"default": {"name": bj.get("name") or brand_dir.name}}}


def resolve_character(brand_dir, wanted=None):
    """解析角色资产路径；wanted 未知时报错，不静默换人。"""
    brand_dir = Path(brand_dir).expanduser().resolve()
    info = characters_info(brand_dir)
    items = info["items"]
    if wanted:
        if wanted not in items:
            raise ValueError("未知角色：%s（可选：%s）" % (wanted, "、".join(items) or "无"))
        cid = wanted
    else:
        cid = info["default"]
    item = items.get(cid) or {}
    if is_structured(brand_dir) and cid:
        cdir = brand_dir / "characters" / cid
        return {
            "id": cid,
            "name": item.get("name") or cid,
            "dir": cdir,
            "presenter": cdir / "presenter.png",
            "avatar": cdir / "avatar" / "image.png",
            "voice": cdir / "voice.json",
            "avatar_prompt": cdir / "avatar_prompt.txt",
        }
    return {
        "id": "default",
        "name": item.get("name") or brand_dir.name,
        "dir": brand_dir,
        "presenter": brand_dir / "presenter.png",
        "avatar": brand_dir / "avatar" / "image.png",
        "voice": brand_dir / "voice.json",
        "avatar_prompt": brand_dir / "avatar_prompt.txt",
    }


def resolve_voice_cfg(brand_dir, wanted=None):
    """读取角色 voice.json；相对 ref 以 voice.json 所在目录为基准，返回绝对路径。"""
    char = resolve_character(brand_dir, wanted)
    vp = char["voice"]
    if not vp.is_file():
        return None
    cfg = _read_json(vp)
    ref = cfg.get("ref") or ""
    if ref:
        rp = Path(ref).expanduser()
        if not rp.is_absolute():
            rp = vp.parent / rp
        cfg["ref"] = str(rp.resolve())
    return cfg


def chibi_info(brand_dir):
    """返回 Q 版变体清单 {"default": id, "items": {id: {"name": ..., "dir": Path, "files": [Path]}}}。"""
    brand_dir = Path(brand_dir).expanduser().resolve()
    idx_path = brand_dir / "chibi" / "index.json"
    if idx_path.is_file():
        idx = _read_json(idx_path)
        items = {}
        for k, v in (idx.get("items") or {}).items():
            d = brand_dir / "chibi" / k
            if not d.is_dir():
                continue
            items[k] = {"name": (v or {}).get("name") or k, "dir": d,
                        "files": sorted(p for p in d.glob("*.png") if p.is_file())}
        default = idx.get("default") if idx.get("default") in items else (next(iter(items), ""))
        return {"default": default, "items": items}
    d = brand_dir / "chibi"
    files = sorted(p for p in d.glob("*.png") if p.is_file()) if d.is_dir() else []
    return {"default": "default", "items": {"default": {"name": "default", "dir": d, "files": files}}}


def resolve_chibi(brand_dir, wanted=None):
    brand_dir = Path(brand_dir).expanduser().resolve()
    info = chibi_info(brand_dir)
    items = info["items"]
    if wanted:
        if wanted not in items:
            raise ValueError("未知 Q 版变体：%s（可选：%s）" % (wanted, "、".join(items) or "无"))
        cid = wanted
    else:
        cid = info["default"]
    item = items.get(cid) or {"name": cid, "dir": brand_dir / "chibi", "files": []}
    return {"id": cid or "default", "name": item.get("name") or cid, "dir": item["dir"], "files": item["files"]}
