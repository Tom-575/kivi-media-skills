"""变量上下文与占位符解析：模板/场景骨架只写 {{brand.*}} / {{content.*}} / {{asset.*}}，生成时注入真实值。

  python scripts/core/variables.py --workdir <wd> [--brand <目录>]

占位符语法：{{ namespace.key }}，允许嵌套 key（如 {{brand.tokens.bg}}）。
整串恰好是一个占位符时保留原始类型（数字/对象/数组）；混合文本则转成字符串。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _cli  # noqa: E402
from _util import read_json, read_text  # noqa: E402
from core import brand as brand_assets  # noqa: E402

SKILL_ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_][A-Za-z0-9_.\-]*)\s*\}\}")
NS = ("brand", "content", "asset")


def _flatten(prefix, value, out):
    """把嵌套对象展开成点路径键，同时保留原对象本身。"""
    if isinstance(value, dict):
        for k, v in value.items():
            _flatten("%s.%s" % (prefix, k), v, out)
    elif isinstance(value, list) and all(isinstance(x, (str, int, float)) for x in value):
        out[prefix] = value
    else:
        out[prefix] = value


def _brand_rel(brand_dir, path):
    try:
        return Path(path).resolve().relative_to(brand_dir).as_posix()
    except ValueError:
        return str(path)


def brand_context(brand_dir, workdir=None):
    brand_dir = Path(brand_dir).expanduser().resolve()
    bj = read_json(brand_dir / "brand.json", {}) or {}
    theme = read_json(brand_dir / "theme.json", {}) or {}
    meta = read_json(Path(workdir) / "meta.json", {}) if workdir else {}
    char = brand_assets.resolve_character(brand_dir, (meta or {}).get("character"))
    chibi_sel = brand_assets.resolve_chibi(brand_dir, (meta or {}).get("chibi"))
    voice = brand_assets.resolve_voice_cfg(brand_dir, (meta or {}).get("character")) or {}
    name = bj.get("name") or brand_dir.name
    logos = [n for n in ("logo_on_light.png", "logo_on_dark.png") if (brand_dir / n).is_file()]
    if not logos:
        logos = sorted(p.name for p in brand_dir.glob("logo*.png") if p.is_file())
    presenter = _brand_rel(brand_dir, char["presenter"]) if char["presenter"].is_file() else ""
    chibi = [_brand_rel(brand_dir, p) for p in chibi_sel["files"]]
    raw = {
        "id": bj.get("id") or brand_dir.name,
        "name": name,
        "channel": bj.get("channel") or name,
        "slogan": bj.get("slogan") or "",
        "logo": logos[0] if logos else "",
        "logo_light": "logo_on_light.png" if "logo_on_light.png" in logos else (logos[0] if logos else ""),
        "logo_dark": "logo_on_dark.png" if "logo_on_dark.png" in logos else (logos[0] if logos else ""),
        "logo_files": logos,
        "watermark": theme.get("watermark", {}),
        "tokens": theme.get("tokens", {}),
        "fonts": theme.get("fonts", {}),
        "layout": theme.get("layout", {}),
        "presenter": presenter,
        "chibi": chibi,
        "character": char["id"],
        "character_name": char["name"],
        "chibi_variant": chibi_sel["id"],
        "voice": voice,
        "dir": str(brand_dir),
    }
    ctx = {}
    for k, v in raw.items():
        ctx["brand." + k] = v
        if isinstance(v, dict):
            _flatten("brand." + k, v, ctx)
    return ctx


def content_context(workdir):
    wd = Path(workdir).expanduser().resolve()
    meta = read_json(wd / "meta.json", {}) or {}
    script = read_json(wd / "script.json", {}) or {}
    copy = read_text(wd / "copy.txt").strip()
    sentences = script.get("sentences") or [s for s in re.split(r"(?<=[。！？!?…])", copy) if s.strip()]
    chapters = script.get("chapters") or []
    raw = {
        "title": meta.get("title") or script.get("title") or (sentences[0][:40] if sentences else ""),
        "copy": copy,
        "sentences": sentences,
        "chapters": chapters,
        "keywords": script.get("keywords") or [],
        "hook": sentences[0] if sentences else "",
        "cta": sentences[-1] if sentences else "",
        "aspect": meta.get("aspect") or "16:9",
        "duration_target": meta.get("duration_target") or 0,
    }
    ctx = {}
    for k, v in raw.items():
        ctx["content." + k] = v
        if isinstance(v, dict):
            _flatten("content." + k, v, ctx)
    return ctx


def asset_context(workdir):
    wd = Path(workdir).expanduser().resolve()
    ctx = {}
    manifest_path = wd / "assets" / "generated" / "manifest.json"
    manifest = read_json(manifest_path, {}) or {}
    assets = {}
    for item in manifest.get("assets") or []:
        if isinstance(item, dict) and item.get("id"):
            assets[str(item["id"])] = item.get("path") or ""
    ctx["asset.root"] = str(wd / "assets")
    ctx["asset.generated_dir"] = str(wd / "assets" / "generated")
    ctx["asset.list"] = assets
    for aid, rel in assets.items():
        ctx["asset." + aid] = rel
    # 收集素材目录（assets/research 等）里的真实文件，按 stem 也可引用
    for sub in ("research", "collected"):
        d = wd / "assets" / sub
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"):
                    rel = str(p.relative_to(wd)).replace("\\", "/")
                    ctx.setdefault("asset." + p.stem, rel)
    return ctx


def build_context(workdir=None, brand_dir=None):
    ctx = {}
    if brand_dir and Path(brand_dir).is_dir():
        ctx.update(brand_context(brand_dir, workdir))
    if workdir and Path(workdir).is_dir():
        ctx.update(content_context(workdir))
        ctx.update(asset_context(workdir))
        # style_tokens：模板声明的命名 token（值本身可引用 brand/content/asset 变量），解析后进 style.*
        st = read_json(Path(workdir) / "design" / "style-template.json", {}) or {}
        for k, v in (st.get("style_tokens") or {}).items():
            ctx["style." + k] = resolve(v, ctx)
        for k, v in (st.get("runtime") or {}).items():
            if isinstance(v, (str, int, float)):
                ctx["runtime." + k] = resolve(v, ctx)
    return ctx


def _lookup(ctx, key):
    if key in ctx:
        return True, ctx[key]
    # 支持取对象子字段但未展开的情况
    parts = key.split(".")
    for i in range(len(parts) - 1, 0, -1):
        head = ".".join(parts[:i])
        if head in ctx and isinstance(ctx[head], dict):
            cur = ctx[head]
            ok = True
            for p in parts[i:]:
                if isinstance(cur, dict) and p in cur:
                    cur = cur[p]
                else:
                    ok = False
                    break
            if ok:
                return True, cur
    return False, None


def resolve(value, ctx):
    """递归替换占位符；找不到的占位符原样保留（由 unresolved 报错）。"""
    if isinstance(value, str):
        m = PLACEHOLDER_RE.fullmatch(value.strip())
        if m:
            ok, v = _lookup(ctx, m.group(1))
            if ok:
                return v
            return value
        def repl(mm):
            ok, v = _lookup(ctx, mm.group(1))
            if not ok:
                return mm.group(0)
            if isinstance(v, (dict, list)):
                return json.dumps(v, ensure_ascii=False)
            return "" if v is None else str(v)
        return PLACEHOLDER_RE.sub(repl, value)
    if isinstance(value, list):
        return [resolve(x, ctx) for x in value]
    if isinstance(value, dict):
        return {k: resolve(v, ctx) for k, v in value.items()}
    return value


def placeholders(value):
    """列出值里出现的所有占位符 key（去重、保序）。"""
    found = []
    def walk(v):
        if isinstance(v, str):
            for m in PLACEHOLDER_RE.finditer(v):
                if m.group(1) not in found:
                    found.append(m.group(1))
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
    walk(value)
    return found


def unresolved(value, ctx):
    return [k for k in placeholders(value) if not _lookup(ctx, k)[0]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir")
    ap.add_argument("--brand")
    a = ap.parse_args()
    ctx = build_context(a.workdir, a.brand)
    _cli.report(keys=sorted(ctx.keys()), context=ctx)
    print("变量上下文：%d 个键" % len(ctx))


if __name__ == "__main__":
    _cli.run(main)
